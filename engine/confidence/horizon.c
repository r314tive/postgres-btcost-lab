/* No warm-up. One new backend for every lifetime and arm. */
#define main original_benchmark_main
#include "wire.c"
#undef main
static const int runs[]={1,5,6,16,64,256};

static void pipeline(int arm,int k,int n) {
    const char *args[]={codes[k],ver[k]};
    ok(PQexec(db,"BEGIN"));
    if(!PQenterPipelineMode(db))fail("enter pipeline");
    for(int i=0;i<n;++i)
        if(!PQsendQueryPrepared(db,names[arm],2,args,NULL,NULL,0))fail("send");
    if(!PQpipelineSync(db))fail("sync");
    for(int i=0;i<n;++i){
        PGresult *r=PQgetResult(db);
        if (!r || PQresultStatus(r)!=PGRES_TUPLES_OK ||
            PQntuples(r)!=1 || PQnfields(r)!=4 || strcmp(PQgetvalue(r,0,0),"1") ||
            strcmp(PQgetvalue(r,0,1),args[0]) || strcmp(PQgetvalue(r,0,2),args[1]) ||
            strcmp(PQgetvalue(r,0,3),"x"))fail("pipeline missing row");
        PQclear(r);
        if(PQgetResult(db)!=NULL)fail("pipeline excess");
    }
    PGresult *r=PQgetResult(db);
    if(!r || PQresultStatus(r)!=PGRES_PIPELINE_SYNC)fail("sync response");
    PQclear(r);
    if(!PQexitPipelineMode(db))fail("exit pipeline");
    ok(PQexec(db,"COMMIT"));
}
static void lifetime(int arm,int k,int n,int mode,const char *host) {
    uint64_t start=ns();
    db=PQconnectdb(arm?"connect_timeout=3 application_name=btprobe":"connect_timeout=3 application_name=btmemory");
    uint64_t established=ns()-start;
    if(PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host))fail("local connection");
    PGresult *p=query("SELECT current_setting('data_directory'),current_database(),current_setting('plan_cache_mode'),current_setting('application_name')",1,4);
    if(strcmp(PQgetvalue(p,0,0),host) || strcmp(PQgetvalue(p,0,1),"btwork") ||
       strcmp(PQgetvalue(p,0,2),"auto") || strcmp(PQgetvalue(p,0,3),arm?"btprobe":"btmemory"))fail("cluster identity");
    PQclear(p);
    start=ns();
    ok(PQprepare(db,names[arm],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
    uint64_t ready=ns();
    if(mode)pipeline(arm,k,n);
    else for(int i=0;i<n;++i)bindrow(arm,k);
    uint64_t ended=ns();
    p=query("SELECT name,generic_plans,custom_plans FROM pg_prepared_statements",1,3);
    if(strcmp(PQgetvalue(p,0,0),names[arm]))fail("statement name");
    uint64_t free_start=ns();
    ok(PQexec(db,"DEALLOCATE ALL"));
    uint64_t dropped=ns();
    printf("[%d,%d,%d,%d,%.3f,%.3f,%.3f,%.3f,%s,%s]",mode,k+7,n,arm,established/1000.,
           (ready-start)/1000.,(ended-ready)/1000.,(dropped-free_start)/1000.,
           PQgetvalue(p,0,1),PQgetvalue(p,0,2));
    PQclear(p);
    PQfinish(db);
    db=NULL;
}
int main(void) {
    const char *host=getenv("PGHOST");
    if(!host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
       !strstr(host,"/.tmp/native/single/data") ||
       !getenv("PGDATABASE") || strcmp(getenv("PGDATABASE"),"btwork"))fail("local lab only");
    for(int i=0;i<2;++i)snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    printf("{\"source\":\"%s\",\"libpq\":%d,\"batches\":[",WIRE_SOURCE,PQlibVersion());
    int first=1;
    for(int h=0;h<6;++h)for(int j=0;j<4;++j)for(int off=0;off<4;++off) {
        int sub=(h+j+off)%4;
        if(!first)putchar(',');
        lifetime(order[j],sub%2,runs[h],sub/2,host);
        first=0;
    }
    puts("]}");
    return 0;
}
