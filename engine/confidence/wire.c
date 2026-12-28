/* Synchronous extended-query client for the isolated Workbench test DB.
 * One connection, two named statements. No server, schema or data changes. */
#define _POSIX_C_SOURCE 200809L
#include <libpq-fe.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#define N 160
#define R 8
#define WARM 12
static const char *names[] = {"baseq", "testq"};
static const int order[R] = {0,1,1,0,1,0,0,1};
static const int shares[] = {0,10,50,100};
static char codes[2][96];
static const char *ver[] = {"7","8"};
static PGconn *db;

static void fail(const char *msg) {
    fprintf(stderr,"wire check failed: %s\n",msg);
    if(db) PQfinish(db);
    exit(3);
}
static uint64_t ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) fail("monotonic");
    return (uint64_t)t.tv_sec*1000000000 + t.tv_nsec;
}
static void ok(PGresult *r) {
    if (!r || PQresultStatus(r)!=PGRES_COMMAND_OK) fail("command");
    PQclear(r);
}
static PGresult *query(const char *cmd, int rows, int cols) {
    PGresult *r=PQexec(db,cmd);
    if (!r || PQresultStatus(r)!=PGRES_TUPLES_OK ||
        PQntuples(r)!=rows || PQnfields(r)!=cols) fail("query shape");
    return r;
}
static void bindrow(int arm,int k) {
    const char *args[]={codes[k],ver[k]};
    PGresult *r=PQexecPrepared(db,names[arm],2,args,NULL,NULL,0);
    if (!r || PQresultStatus(r)!=PGRES_TUPLES_OK ||
        PQntuples(r)!=1 || PQnfields(r)!=4 ||
        strcmp(PQgetvalue(r,0,0),"1") || strcmp(PQgetvalue(r,0,1),args[0]) ||
        strcmp(PQgetvalue(r,0,2),args[1]) || strcmp(PQgetvalue(r,0,3),"x")) fail("wrong result");
    PQclear(r);
}
static int cmp(const void *x,const void *y) {
    uint64_t a=*(const uint64_t*)x, b=*(const uint64_t*)y;
    return (a>b)-(a<b);
}
static void identity(int arm) {
    ok(PQexec(db,arm ? "SET application_name='btprobe'" : "SET application_name='plain'"));
}
static void explain(int arm) {
    char cmd[384];
    snprintf(cmd,sizeof(cmd),"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE %s('%s',7)",names[arm],codes[0]);
    PGresult *p=query(cmd,1,1);
    for(const char *s=PQgetvalue(p,0,0);*s;s++) if(*s!='\n' && *s!='\r') putchar(*s);
    PQclear(p);
}
static void counters(void) {
    PGresult *r=query("SELECT name,generic_plans,custom_plans FROM pg_prepared_statements "
        "WHERE name IN ('baseq','testq') ORDER BY 1",2,3);
    printf("[");
    for(int i=0;i<2;++i) {
        if(strcmp(PQgetvalue(r,i,0),names[i])) fail("lost statement");
        printf("%s[%s,%s]",i?",":"",PQgetvalue(r,i,1),PQgetvalue(r,i,2));
    }
    printf("]");
    PQclear(r);
}
static void test(int automatic) {
    ok(PQexec(db,automatic ? "SET plan_cache_mode=auto" : "SET plan_cache_mode=force_generic_plan"));
    printf("{\"mode\":\"%s\",\"plans\":[",automatic?"auto":"generic");
    for(int arm=0;arm<2;++arm) {
        identity(arm);
        ok(PQprepare(db,names[arm],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
        for(int i=0;i<WARM;++i) bindrow(arm,i%2);
        if(arm) putchar(',');
        explain(arm);
    }
    printf("],\"before\":");
    counters();
    printf(",\"batches\":[");
    int first=1;
    for(int tx=0;tx<2;++tx) {
        for(int w=0;w<4;++w) {
            int pct=shares[tx?3-w:w];
            for(int j=0;j<R;++j) {
                int arm=order[j];
                identity(arm);
                uint64_t lat[N];
                int keys[N];
                for(int i=0;i<N;++i) keys[i]=((i*73+17*(j/2))%N < N*pct/100) ? 0 : 1;
                uint64_t begin=ns();
                if(tx) ok(PQexec(db,"BEGIN"));
                for(int i=0;i<N;++i) {
                    uint64_t t=ns();
                    bindrow(arm,keys[i]);
                    lat[i]=ns()-t;
                }
                if(tx) ok(PQexec(db,"COMMIT"));
                uint64_t elapsed=ns()-begin;
                qsort(lat,N,sizeof(*lat),cmp);
                printf("%s[%d,%d,%d,%.5f,%.3f,%.3f,%.3f]",first?"":",",tx,pct,arm,
                       elapsed/(N*1000.),lat[(N+1)/2-1]/1000.,
                       lat[(95*N+99)/100-1]/1000.,lat[(99*N+99)/100-1]/1000.);
                first=0;
            }
        }
    }
    printf("],\"after\":");
    counters();
    printf("}");
    ok(PQexec(db,"DEALLOCATE ALL"));
}
int main(void) {
    const char *host=getenv("PGHOST");
    if (!host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
        !strstr(host,"/.tmp/native/single/data") ||
        !getenv("PGDATABASE") || strcmp(getenv("PGDATABASE"),"btwork")) fail("local lab only");
    db=PQconnectdb("connect_timeout=3");
    if(PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host)) fail("local connection");
    PGresult *p=query("SELECT current_setting('data_directory'),current_database(),"
                      "current_setting('block_size'),pg_backend_pid()::text",1,4);
    if(strcmp(PQgetvalue(p,0,0),host) || strcmp(PQgetvalue(p,0,1),"btwork") ||
       strcmp(PQgetvalue(p,0,2),"8192"))fail("unexpected cluster");
    PQclear(p);
    for(int i=0;i<2;++i)snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    printf("{\"source\":\"%s\",\"libpq\":%d,\"n\":%d,\"warm\":%d,\"tests\":[",WIRE_SOURCE,PQlibVersion(),N,WARM);
    test(0);
    putchar(',');
    test(1);
    puts("]}");
    PQfinish(db);
    return 0;
}
