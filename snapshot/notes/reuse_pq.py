"""C client protocol check. Outside of EXPLAIN. Time PQexecPrepared alone, verify every value."""
import hashlib
CODE=r'''
#define _POSIX_C_SOURCE 200809L
#include <libpq-fe.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
static void check(PGconn *c,PGresult *r) {
    if (!r || (PQresultStatus(r)!=PGRES_TUPLES_OK && PQresultStatus(r)!=PGRES_COMMAND_OK)) {
        fprintf(stderr,"%s",PQerrorMessage(c));
        exit(3);
    }
}
static uint64_t stamp(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) exit(2);
    return 1000000000ULL*t.tv_sec+t.tv_nsec;
}
int main(void) {
    PGconn *c=PQconnectdb("dbname=trial");
    char line[8192];
    if (PQstatus(c)!=CONNECTION_OK) return 2;
    while (fgets(line,sizeof(line),stdin)) {
        PGresult *r;
        char *end=strchr(line,'\n');
        if (!end) return 4;
        *end='\0';
        if (line[0]=='!') {
            r=PQprepare(c,"probe",line+1,2,NULL);
            check(c,r);
        } else if (line[0]=='?') {
            char *argv[2],*sep;
            int n;
            uint64_t now,spent;
            argv[0]=line+1;
            sep=strchr(argv[0],'|'); if (!sep) return 8;
            *sep=0; argv[1]=sep+1;
            sep=strchr(argv[1],'|'); if (!sep) return 8;
            *sep=0; n=atoi(sep+1);
            now=stamp();
            r=PQexecPrepared(c,"probe",2,(const char*const*)argv,NULL,NULL,0);
            spent=stamp()-now;
            check(c,r);
            if (PQnfields(r)!=1 || PQftype(r,0)!=20 || PQntuples(r)!=n) return 5;
            for (int i=0;i<n;++i)
                if (PQgetisnull(r,i,0) || strcmp(PQgetvalue(r,i,0),argv[1])) return 6;
            printf("[{\"Plan\":{\"ns\":%llu,\"n\":%d}}]\n",(unsigned long long)spent,n);
        } else if (line[0]=='#') {
            r=PQexec(c,"SELECT custom_plans,generic_plans FROM pg_prepared_statements WHERE name='probe'");
            check(c,r);
            if (PQntuples(r)!=1) return 7;
            printf("[{\"Plan\":{\"C\":%s,\"G\":%s}}]\n",PQgetvalue(r,0,0),PQgetvalue(r,0,1));
        } else {
            r=PQexec(c,line);
            check(c,r);
        }
        PQclear(r);
    }
    PQfinish(c);
    return 0;
}
'''
def fingerprint():return hashlib.sha256(CODE.encode()).hexdigest()
