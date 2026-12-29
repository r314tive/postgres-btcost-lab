/* Fixed work on four independent libpq connections at a time.
 * This client is only for the local disposable Workbench cluster. */
#define _GNU_SOURCE
#define main original_benchmark_main
#include "wire.c"
#undef main
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <inttypes.h>

enum { READERS = 4, MODES = 4, CALLS = 240, BLOCKS = R * MODES };
enum { ONLY8, EVEN, ONE, ONLY7 };
typedef struct {
    uint64_t start, finish;
    int sevens;
} Sample;
typedef struct {
    int pid;
    char plans[2][8192];
    int counts[2][2][2];  /* before/after, statement, generic/custom */
} Connection;
typedef struct {
    Connection sessions[MODES];
    Sample sample[BLOCKS];
} Reader;

static int commands[READERS][2], replies[READERS][2];
static Reader *reports;

static void send_token(int fd, char v) {
    if (write(fd, &v, 1) != 1) fail("send");
}
static void expect(int fd, char v) {
    char actual;
    if (read(fd, &actual, 1) != 1 || actual != v) fail("barrier");
}

static void app(int arm) {
    ok(PQexec(db, arm ? "SET application_name='btprobe'" :
                       "SET application_name='btmemory'"));
}

static void check_plans(Connection *c, int after) {
    PGresult *r = query("SELECT name,generic_plans,custom_plans "
                        "FROM pg_prepared_statements ORDER BY name", 2, 3);
    for (int a=0; a<2; ++a) {
        int *counts = c->counts[after][a];
        counts[0] = atoi(PQgetvalue(r,a,1));
        counts[1] = atoi(PQgetvalue(r,a,2));
        if (strcmp(PQgetvalue(r,a,0), names[a]) ||
            counts[0] != WARM+1-5 + after*CALLS*(R/2) || counts[1] != 5)
            fail("prepared statement counts");
    }
    PQclear(r);
}

static PGconn *open_session(Connection *c, const char *host) {
    db = PQconnectdb("connect_timeout=3");
    if (PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host)) fail("local connection");
    PGresult *r = query("SELECT current_setting('data_directory'),current_database(),"
                        "current_setting('plan_cache_mode')", 1, 3);
    if (strcmp(PQgetvalue(r,0,0),host) || strcmp(PQgetvalue(r,0,1),"btwork") ||
        strcmp(PQgetvalue(r,0,2),"auto")) fail("cluster identity");
    PQclear(r);
    c->pid = PQbackendPID(db);
    for (int a=0; a<2; ++a) {
        char cmd[384];
        app(a);
        ok(PQprepare(db,names[a],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
        for (int i=0; i<WARM; ++i) bindrow(a,i%2);
        snprintf(cmd,sizeof(cmd),
                 "EXPLAIN (ANALYZE, TIMING OFF, COSTS OFF, SUMMARY OFF, FORMAT JSON) "
                 "EXECUTE %s('%s',7)", names[a],codes[0]);
        r = query(cmd,1,1);
        if ((size_t)PQgetlength(r,0,0) >= sizeof(c->plans[a])) fail("plan length");
        strcpy(c->plans[a], PQgetvalue(r,0,0));
        PQclear(r);
    }
    check_plans(c,0);
    return db;
}

static int key7(int mode, int pair, int w, int i) {
    if (mode == ONE) return w == pair;
    if (mode == EVEN) return (i+w+pair)%READERS == 0;
    return mode == ONLY7;
}

static void reader(int w, const char *host) {
    int in = commands[w][0], out = replies[w][1];
    PGconn *sessions[MODES];
    Reader *mine = &reports[w];
    alarm(120);
    for (int k=0; k<READERS; ++k) {
        close(commands[k][1]);
        close(replies[k][0]);
        if (k!=w) {
            close(commands[k][0]);
            close(replies[k][1]);
        }
    }
    for (int m=0; m<MODES; ++m)
        sessions[m] = open_session(&mine->sessions[m],host);
    for (int b=0; b<BLOCKS; ++b) {
        int j = b/MODES, m = (j+b%MODES)%MODES;
        int keys[CALLS];
        Sample *s = &mine->sample[b];
        expect(in,'P');
        db = sessions[m];
        app(order[j]);
        s->sevens = 0;
        for (int i=0; i<CALLS; ++i) {
            keys[i] = key7(m,j/2,w,i) ? 0 : 1;
            s->sevens += keys[i] == 0;
        }
        send_token(out,'R');
        expect(in,'G');
        s->start = ns();
        for (int i=0; i<CALLS; ++i) bindrow(order[j],keys[i]);
        s->finish = ns();
        send_token(out,'D');
    }
    expect(in,'F');
    for (int m=0; m<MODES; ++m) {
        db = sessions[m];
        check_plans(&mine->sessions[m],1);
        ok(PQexec(db,"DEALLOCATE ALL"));
        PQfinish(db);
        db = NULL;
    }
    _exit(0);
}

static void tell_all(char v, int first) {
    for (int i=0; i<READERS; ++i) send_token(commands[(first+i)%READERS][1],v);
}

static void wait_all(char v) {
    for (int w=0; w<READERS; ++w) expect(replies[w][0],v);
}

static void print_connection(Connection *c) {
    printf("{\"pid\":%d,\"plans\":[", c->pid);
    for (int a=0; a<2; ++a) {
        if (a) putchar(',');
        for (char *p=c->plans[a]; *p; ++p)
            if (*p!='\n' && *p!='\r') putchar(*p);
    }
    printf("],\"counts\":[");
    for (int i=0; i<2; ++i) {
        int (*v)[2] = c->counts[i];
        printf("%s[[%d,%d],[%d,%d]]",i?",":"",v[0][0],v[0][1],v[1][0],v[1][1]);
    }
    printf("]}");
}

int main(void) {
    const char *host = getenv("PGHOST");
    uint64_t start[BLOCKS], stop[BLOCKS];
    pid_t pid[READERS];
    if (!host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
        !strstr(host,"/.tmp/native/single/data") ||
        !getenv("PGDATABASE") || strcmp(getenv("PGDATABASE"),"btwork"))
        fail("local lab only");
    alarm(135);
    for (int i=0; i<2; ++i)
        snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    reports = mmap(NULL, READERS*sizeof(Reader), PROT_READ|PROT_WRITE,
                   MAP_SHARED|MAP_ANONYMOUS, -1, 0);
    if (reports == MAP_FAILED) fail("shared reports");
    for (int w=0; w<READERS; ++w)
        if (pipe(commands[w]) || pipe(replies[w])) fail("pipe");
    /* Fork before opening any database connection. */
    for (int w=0; w<READERS; ++w) {
        pid[w] = fork();
        if (pid[w]<0) fail("fork");
        if (!pid[w]) reader(w,host);
    }
    for (int w=0; w<READERS; ++w) {
        close(commands[w][0]);
        close(replies[w][1]);
    }
    for (int b=0; b<BLOCKS; ++b) {
        tell_all('P',0);
        wait_all('R');
        start[b]=ns();
        tell_all('G',b%READERS);
        wait_all('D');
        stop[b]=ns();
    }
    tell_all('F',0);
    for (int w=0; w<READERS; ++w) {
        int status;
        if (waitpid(pid[w],&status,0)!=pid[w] || !WIFEXITED(status) || WEXITSTATUS(status))
            fail("reader exit");
    }
    printf("{\"source\":\"%s\",\"libpq\":%d,\"n\":%d,\"sessions\":[",
           WIRE_SOURCE,PQlibVersion(),CALLS);
    for (int w=0; w<READERS; ++w)
        for (int m=0; m<MODES; ++m) {
            if (w || m) putchar(',');
            print_connection(&reports[w].sessions[m]);
        }
    printf("],\"blocks\":[");
    for (int b=0; b<BLOCKS; ++b) {
        int j=b/MODES, m=(j+b%MODES)%MODES;
        printf("%s[%d,%d,%d,%" PRIu64,b?",":"",m,order[j],b%READERS,stop[b]-start[b]);
        for (int w=0; w<READERS; ++w) {
            Sample *s = &reports[w].sample[b];
            printf(",[%d,%" PRIu64 ",%" PRIu64 "]",s->sevens,
                   s->start-start[b],s->finish-start[b]);
        }
        putchar(']');
    }
    puts("]}");
    return 0;
}
