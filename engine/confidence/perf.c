/* No server hooks or per-request timers. Check all result fields in all modes. */
#define main original_benchmark_main
#include "wire.c"
#undef main
#define CALLS 120

static void perf_identity(int arm) {
    ok(PQexec(db,arm ? "SET application_name='btprobe'" : "SET application_name='btmemory'"));
}
static void memory_sample(void) {
    PGresult *r=query("SELECT count(*),coalesce(sum(total_bytes),0),coalesce(sum(total_nblocks),0) "
                      "FROM pg_backend_memory_contexts WHERE name='Lab Btree Batch'",1,3);
    printf("[%s,%s,%s]",PQgetvalue(r,0,0),PQgetvalue(r,0,1),PQgetvalue(r,0,2));
    PQclear(r);
}
static void pipe_block(int arm, int depth, int *keys) {
    if(!PQenterPipelineMode(db))fail("pipeline start");
    for(int start=0; start<CALLS; start+=depth) {
        for(int i=start;i<start+depth;i++){
            int k=keys[i];
            const char *args[]={codes[k],ver[k]};
            if(!PQsendQueryPrepared(db,names[arm],2,args,NULL,NULL,0))fail("submit");
        }
        if(!PQpipelineSync(db))fail("pipeline sync");
        for(int i=start;i<start+depth;i++){
            int k=keys[i];
            PGresult *r=PQgetResult(db);
            if(!r || PQresultStatus(r)!=PGRES_TUPLES_OK || PQntuples(r)!=1 || PQnfields(r)!=4 ||
               strcmp(PQgetvalue(r,0,0),"1") || strcmp(PQgetvalue(r,0,1),codes[k]) ||
               strcmp(PQgetvalue(r,0,2),ver[k]) || strcmp(PQgetvalue(r,0,3),"x"))fail("pipeline value");
            PQclear(r);
            if(PQgetResult(db))fail("pipeline extra");
        }
        PGresult *r=PQgetResult(db);
        if(!r || PQresultStatus(r)!=PGRES_PIPELINE_SYNC)fail("pipeline boundary");
        PQclear(r);
    }
    if(!PQexitPipelineMode(db))fail("pipeline end");
}

static void block(int mode,int j,int pct) {
    int arm=order[j];
    int keys[CALLS];
    for(int i=0;i<CALLS;++i) keys[i]=((i*73+17*(j/2))%CALLS<CALLS*pct/100)?0:1;
    perf_identity(arm);
    uint64_t start=ns();
    if(mode)ok(PQexec(db,"BEGIN"));
    if(mode<2)for(int i=0;i<CALLS;++i)bindrow(arm,keys[i]);
    else pipe_block(arm,mode==2?8:CALLS,keys);
    if(mode)ok(PQexec(db,"COMMIT"));
    uint64_t elapsed=ns()-start;
    printf("[%d,%d,%d,%.5f]",mode,pct,arm,elapsed/(CALLS*1000.));
}

int main(void) {
    const char *host=getenv("PGHOST");
    if(!host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
       !strstr(host,"/.tmp/native/single/data") ||
       !getenv("PGDATABASE") || strcmp(getenv("PGDATABASE"),"btwork"))fail("local lab only");
    db=PQconnectdb("connect_timeout=3");
    if(PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host))fail("local connection");
    PGresult *p=query("SELECT current_setting('data_directory'),current_database()",1,2);
    if(strcmp(PQgetvalue(p,0,0),host) || strcmp(PQgetvalue(p,0,1),"btwork"))fail("cluster identity");
    PQclear(p);
    for(int i=0;i<2;++i)snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    ok(PQexec(db,"SET plan_cache_mode=auto"));
    printf("{\"n\":%d,\"source\":\"%s\",\"libpq\":%d,\"memory0\":",CALLS,WIRE_SOURCE,PQlibVersion());
    memory_sample();
    printf(",\"plans\":[");
    for(int a=0;a<2;a++){
        perf_identity(a);
        ok(PQprepare(db,names[a],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
        for(int i=0;i<WARM;++i)bindrow(a,i%2);
        if(a)putchar(',');
        explain(a);
    }
    printf("],\"memory1\":");
    memory_sample();
    printf(",\"before\":");
    counters();
    printf(",\"batches\":[");
    int first=1;
    for(int w=0;w<4;++w)for(int j=0;j<R;++j)for(int m=0;m<4;++m){
        if(!first)putchar(',');
        block((m+w+j)%4,j,shares[w]);
        first=0;
    }
    printf("],\"after\":");
    counters();
    printf(",\"memory2\":");
    memory_sample();
    ok(PQexec(db,"DEALLOCATE ALL"));
    printf(",\"memory3\":");
    memory_sample();
    puts("}");
    PQfinish(db);
    return 0;
}
