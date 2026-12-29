/* Included in the placement client. One implicit transaction per call.
 * The largest group contains eight small, fixed, local requests. */
static int exchange(int arm, const int *keys) {
    int window=arm<2 ? 1 : 8;
    int a=arm%2;
    int syncs=0;
    if (calls%window || PQisnonblocking(db) ||
        PQtransactionStatus(db)!=PQTRANS_IDLE || !PQenterPipelineMode(db))
        fail("pipeline entry");
    for (int base=0;base<calls;base+=window) {
        for (int i=base;i<base+window;++i) {
            int k=keys[i];
            const char *args[]={codes[k],ver[k]};
            if (!PQsendQueryPrepared(db,names[a],2,args,NULL,NULL,0) ||
                !PQsendPipelineSync(db)) fail("send with sync");
        }
        if (PQflush(db)!=0) fail("flush");
        for (int i=base;i<base+window;++i) {
            int k=keys[i];
            PGresult *r=PQgetResult(db);
            if (!r || PQresultStatus(r)!=PGRES_TUPLES_OK ||
                PQntuples(r)!=1 || PQnfields(r)!=4 ||
                strcmp(PQgetvalue(r,0,0),"1") || strcmp(PQgetvalue(r,0,1),codes[k]) ||
                strcmp(PQgetvalue(r,0,2),ver[k]) || strcmp(PQgetvalue(r,0,3),"x"))
                fail("wrong result");
            PQclear(r);
            if (PQgetResult(db)) fail("result boundary");
            r=PQgetResult(db);
            if (!r || PQresultStatus(r)!=PGRES_PIPELINE_SYNC) fail("missing sync");
            PQclear(r);
            ++syncs;
        }
    }
    if (PQgetResult(db) || !PQexitPipelineMode(db) ||
        PQtransactionStatus(db)!=PQTRANS_IDLE || syncs!=calls) fail("pipeline exit");
    return syncs;
}

static void turns_group(int code) {
    const int readers[]={1,2,3,4,6,8,12,4,4};
    const int seq[4][4]={{0,1,3,2},{1,2,0,3},{2,3,1,0},{3,0,2,1}};
    if (code<0 || code>=9) fail("unknown group");
    policy=code==8 ? ACROSS : code==7 ? TOGETHER : WIDE;
    n=readers[code];
    modes=2;
    blocks=32;
    calls=960/n;
    if (calls%8 || blocks>MAX_BLOCKS) fail("pipeline size");
    memset(schedule,0,sizeof(schedule));
    for (int j=0;j<blocks;++j) {
        Block *b=&schedule[j];
        b->pair=j/8;
        b->mode=(j+b->pair+rank+epoch)%modes;
        b->arm=seq[(rank+epoch+b->pair)%4][(j/2)%4];
        b->hot=(rank+2*epoch+b->pair)%n;
        b->first=(2*rank+5*epoch+3*b->pair)%n;
    }
}
