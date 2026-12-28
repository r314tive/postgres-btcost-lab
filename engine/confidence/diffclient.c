/* Compile with the same libpq and connection guards as the user-facing timing. */
#define main original_benchmark_main
#include "wire.c"
#undef main
#define NCALL 256

static void pipeline(int arm,int k) {
    const char *args[]={codes[k],ver[k]};
    if (!PQenterPipelineMode(db)) fail("enter pipeline");
    for(int i=0;i<NCALL;i++) {
        if(!PQsendQueryPrepared(db,names[arm],2,args,NULL,NULL,0))fail("send");
    }
    if(!PQpipelineSync(db))fail("sync");
    for(int i=0;i<NCALL;i++){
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
}

static void block(int mode,int arm,int k) {
    char cmd[2048];
    identity(arm);
    snprintf(cmd,sizeof(cmd),
        "DO $d$ DECLARE got record; BEGIN FOR i IN 1..%d LOOP "
        "EXECUTE 'EXECUTE %s(''%s'',%s)' INTO STRICT got; "
        "IF got.ver IS DISTINCT FROM %s OR got.code IS DISTINCT FROM '%s' "
        "OR got.tenant IS DISTINCT FROM 1 OR got.pad IS DISTINCT FROM 'x' THEN "
        "RAISE EXCEPTION 'SPI result mismatch'; END IF; END LOOP; END $d$;",
        NCALL,names[arm],codes[k],ver[k],ver[k],codes[k]);
    ok(PQexec(db,"BEGIN"));
    PGresult *before=query("SELECT pg_temp.bt_phase_read(),"
        "pg_stat_get_xact_idx_numscans('acct_u'::regclass),"
        "pg_stat_get_xact_idx_numscans('acct_ver'::regclass),"
        "pg_stat_get_xact_idx_tuples_returned('acct_u'::regclass),"
        "pg_stat_get_xact_idx_tuples_returned('acct_ver'::regclass)",1,5);
    uint64_t start=ns();
    if(mode==0)for(int i=0;i<NCALL;i++)bindrow(arm,k);
    if(mode==1)pipeline(arm,k);
    if(mode==2)ok(PQexec(db,cmd));
    uint64_t elapsed=ns()-start;
    PGresult *p=query("SELECT pg_temp.bt_phase_read(),"
        "pg_stat_get_xact_idx_numscans('acct_u'::regclass),"
        "pg_stat_get_xact_idx_numscans('acct_ver'::regclass),"
        "pg_stat_get_xact_idx_tuples_returned('acct_u'::regclass),"
        "pg_stat_get_xact_idx_tuples_returned('acct_ver'::regclass)",1,5);
    printf("[%d,%d,%d,%.5f,%s,%s,%s,%s,%s,[%s,%s,%s,%s]]",mode,arm,k+7,elapsed/(NCALL*1000.),
       PQgetvalue(p,0,0),PQgetvalue(p,0,1),PQgetvalue(p,0,2),PQgetvalue(p,0,3),PQgetvalue(p,0,4),
       PQgetvalue(before,0,1),PQgetvalue(before,0,2),PQgetvalue(before,0,3),PQgetvalue(before,0,4));
    PQclear(before);
    PQclear(p);
    ok(PQexec(db,"COMMIT"));
}

int main(void) {
    const char *host=getenv("PGHOST");
    if (!host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
        !strstr(host,"/.tmp/native/single/data") ||
        !getenv("PGDATABASE") || strcmp(getenv("PGDATABASE"),"btwork")) fail("local lab only");
    db=PQconnectdb("connect_timeout=3");
    if(PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host)) fail("local connection");
    PGresult *p=query("SELECT current_setting('data_directory'),current_database()",1,2);
    if(strcmp(PQgetvalue(p,0,0),host) || strcmp(PQgetvalue(p,0,1),"btwork")) fail("cluster identity");
    PQclear(p);
    ok(PQexec(db,"SET plan_cache_mode=auto"));
    ok(PQexec(db,"CREATE TEMP TABLE init_phase(i int)"));
    ok(PQexec(db,"CREATE FUNCTION pg_temp.bt_phase_read() RETURNS text AS '" PHASE_PATH "', 'bt_phase_read' LANGUAGE C VOLATILE"));
    p=query("SELECT pg_temp.bt_phase_read()",1,1);
    PQclear(p);
    for(int i=0;i<2;++i)snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    printf("{\"source\":\"%s\",\"n\":%d,\"plans\":[",WIRE_SOURCE,NCALL);
    for(int arm=0;arm<2;++arm){
        identity(arm);
        ok(PQprepare(db,names[arm],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
        for(int i=0;i<WARM;++i)bindrow(arm,i%2);
        if(arm)putchar(',');
        explain(arm);
    }
    printf("],\"before\":");
    counters();
    printf(",\"batches\":[");
    int first=1;
    for(int k=0;k<2;k++)for(int j=0;j<R;j++)for(int offset=0;offset<3;offset++){
        if(!first)putchar(',');
        block((j+offset)%3,order[j],k);
        first=0;
    }
    printf("],\"after\":");
    counters();
    puts("}");
    PQfinish(db);
    return 0;
}
