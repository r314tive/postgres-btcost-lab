/* One control and three uses of the same generic statement. */
#define _GNU_SOURCE
#define main original_benchmark_main
#include "wire.c"
#undef main
#include <inttypes.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

enum { MODES=4, ARMS=4, BLOCKS=64, LIMIT=8, TOTAL=960 };
enum { A, B, C, D };

typedef struct {
    int pid, counts[2][2][2];
    char plans[6][8192]; /* A7, B7, B8, C7, C8, B7 after timing */
} Session;

typedef struct {
    int sevens;
    uint64_t start, finish;
} Sample;

typedef struct {
    Session session[MODES];
    Sample sample[BLOCKS];
} Reader;

typedef struct {
    int mode, arm, pair, hot, first;
    uint64_t start, finish, monitoring;
    uint64_t stats[LIMIT][3];
} Block;

static int epoch, rank, n, calls;
static int commands[LIMIT][2], replies[LIMIT][2];
static pid_t children[LIMIT];
static Reader *reports;
static Block schedule[BLOCKS];
static cpu_set_t allowed;

static void send_token(int fd, char token) {
    if (write(fd,&token,1)!=1) fail("send");
}

static void expect(int fd, char token) {
    char v;
    if (read(fd,&v,1)!=1 || v!=token) fail("barrier");
}

static void release(char token, int first) {
    for (int i=0;i<n;++i) send_token(commands[(first+i)%n][1],token);
}

static void wait_for(char token) {
    for (int w=0;w<n;++w) expect(replies[w][0],token);
}

static void check_affinity(int pid) {
    cpu_set_t set;
    CPU_ZERO(&set);
    if (sched_getaffinity(pid,sizeof(set),&set) || !CPU_EQUAL(&set,&allowed))
        fail("session affinity");
}

/* Only the backend of the connection doing the next block. */
static void snapshot(Block *b, int after) {
    uint64_t begin=ns();
    for (int w=0;w<n;++w) {
        char path[64];
        uint64_t v[3];
        int pid=reports[w].session[b->mode].pid;
        snprintf(path,sizeof(path),"/proc/%d/schedstat",pid);
        FILE *f=fopen(path,"r");
        if (!f || fscanf(f,"%" SCNu64 " %" SCNu64 " %" SCNu64,
                         &v[0],&v[1],&v[2])!=3 || fclose(f)) fail("schedstat");
        for (int i=0;i<3;++i) {
            uint64_t *item=&b->stats[w][i];
            if (after && v[i]<*item) fail("scheduler counter");
            *item=after ? v[i]-*item : v[i];
        }
    }
    b->monitoring+=ns()-begin;
}

static void app(int a) {
    ok(PQexec(db,(a==B || a==D) ? "SET application_name='btprobe'" :
                                  "SET application_name='btmemory'"));
}

static void read_price_plan(Session *s, int slot, int statement, int key) {
    char cmd[384];
    snprintf(cmd,sizeof(cmd),
             "EXPLAIN (ANALYZE, TIMING OFF, BUFFERS OFF, COSTS OFF, SUMMARY OFF, FORMAT JSON) "
             "EXECUTE %s('%s',%s)",names[statement],codes[key],ver[key]);
    PGresult *r=query(cmd,1,1);
    if ((size_t)PQgetlength(r,0,0)>=sizeof(s->plans[slot])) fail("plan length");
    strcpy(s->plans[slot],PQgetvalue(r,0,0));
    PQclear(r);
}

static void check_counts(Session *s, int after) {
    PGresult *r=query("SELECT name,generic_plans,custom_plans "
                      "FROM pg_prepared_statements ORDER BY name",2,3);
    for (int i=0;i<2;++i) {
        int *v=s->counts[after][i];
        v[0]=atoi(PQgetvalue(r,i,1));
        v[1]=atoi(PQgetvalue(r,i,2));
        if (strcmp(PQgetvalue(r,i,0),names[i]) || v[1]!=5 ||
            v[0]!=WARM-5+(i?4:1)+after*calls*(i?12:4)) fail("plan counts");
    }
    PQclear(r);
}

static PGconn *warm(Session *s, const char *host) {
    db=PQconnectdb("connect_timeout=3");
    if (PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host) ||
        strcmp(PQdb(db),"btwork") || PQbackendPID(db)<=0) fail("local connection");
    PGresult *r=query("SELECT current_setting('data_directory'),pg_backend_pid(),"
                      "current_setting('plan_cache_mode')",1,3);
    s->pid=PQbackendPID(db);
    if (strcmp(PQgetvalue(r,0,0),host) || atoi(PQgetvalue(r,0,1))!=s->pid ||
        strcmp(PQgetvalue(r,0,2),"auto")) fail("cluster identity");
    PQclear(r);
    check_affinity(s->pid);
    for (int a=A;a<=B;++a) {
        app(a);
        ok(PQprepare(db,names[a],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
        for (int i=0;i<WARM;++i) bindrow(a,i%2);
        if (a==A) read_price_plan(s,0,A,0);
    }
    ok(PQexec(db,"SET btcost.price='on'"));
    read_price_plan(s,1,B,0);
    read_price_plan(s,2,B,1);
    app(C);
    read_price_plan(s,3,B,0);
    read_price_plan(s,4,B,1);
    check_counts(s,0);
    return db;
}

static void worker(int w, const char *host) {
    PGconn *connections[MODES];
    Reader *mine=&reports[w];
    int in=commands[w][0], out=replies[w][1];
    alarm(210);
    for (int i=0;i<n;++i) {
        close(commands[i][1]);
        close(replies[i][0]);
        if (i!=w) {
            close(commands[i][0]);
            close(replies[i][1]);
        }
    }
    check_affinity(0);
    for (int m=0;m<MODES;++m) connections[m]=warm(&mine->session[m],host);
    for (int j=0;j<BLOCKS;++j) {
        Block *b=&schedule[j];
        Sample *s=&mine->sample[j];
        int keys[TOTAL], pos=(w+n-b->hot)%n;
        int statement=b->arm==A ? A : B;
        expect(in,'P');
        db=connections[b->mode];
        app(b->arm);
        if (PQbackendPID(db)!=mine->session[b->mode].pid) fail("changed connection");
        for (int i=0;i<calls;++i) {
            int phase=(i+pos+b->pair)%4;
            int k=b->mode==0 ? phase==0 :
                  b->mode==1 ? phase<n-4*pos : b->mode==3;
            keys[i]=k ? 0 : 1;
            s->sevens+=k;
        }
        send_token(out,'R');
        expect(in,'G');
        s->start=ns();
        for (int i=0;i<calls;++i) bindrow(statement,keys[i]);
        s->finish=ns();
        send_token(out,'D');
    }
    expect(in,'F');
    for (int m=0;m<MODES;++m) {
        db=connections[m];
        check_counts(&mine->session[m],1);
        app(B);
        read_price_plan(&mine->session[m],5,B,0);
        ok(PQexec(db,"DEALLOCATE ALL"));
        PQfinish(db);
        db=NULL;
    }
    _exit(0);
}

static void print_session(Session *s) {
    printf("{\"pid\":%d,\"plans\":[",s->pid);
    for (int a=0;a<6;++a) {
        if (a) putchar(',');
        for (char *p=s->plans[a];*p;++p)
            if (*p!='\n' && *p!='\r') putchar(*p);
    }
    printf("],\"counts\":[");
    for (int i=0;i<2;++i) {
        int (*v)[2]=s->counts[i];
        printf("%s[[%d,%d],[%d,%d]]",i?",":"",v[0][0],v[0][1],v[1][0],v[1][1]);
    }
    printf("]}");
}

static void print_group(void) {
    printf("{\"n\":%d,\"calls\":%d,\"workers\":[",n,calls);
    for (int w=0;w<n;++w) {
        printf("%s{\"pid\":%d,\"sessions\":[",w?",":"",(int)children[w]);
        for (int m=0;m<MODES;++m) {
            if (m) putchar(',');
            print_session(&reports[w].session[m]);
        }
        printf("]}");
    }
    printf("],\"blocks\":[");
    for (int j=0;j<BLOCKS;++j) {
        Block *b=&schedule[j];
        printf("%s[%d,%d,%d,%d,%d,%" PRIu64 ",%" PRIu64,
               j?",":"",b->mode,b->arm,b->pair,b->hot,b->first,
               b->finish-b->start,b->monitoring);
        for (int w=0;w<n;++w) {
            Sample *s=&reports[w].sample[j];
            uint64_t *v=b->stats[w];
            printf(",[%d,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "]",
                   s->sevens,s->start-b->start,s->finish-b->start,v[0],v[1],v[2]);
        }
        putchar(']');
    }
    printf("]}");
}

static void group(const char *host) {
    const int step[]={0,1,3,2};
    if (n!=1 && n!=4 && n!=8) fail("width");
    calls=TOTAL/n;
    memset(schedule,0,sizeof(schedule));
    for (int j=0;j<BLOCKS;++j) {
        Block *b=&schedule[j];
        int p=j/16, t=(j/4)%4;
        b->mode=(t+j%4+p+rank+epoch)%4;
        b->arm=(step[t]+p+rank+epoch)%ARMS;
        b->pair=p;
        b->hot=(rank+2*epoch+p)%n;
        b->first=(2*rank+5*epoch+3*p)%n;
    }
    reports=mmap(NULL,n*sizeof(Reader),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if (reports==MAP_FAILED) fail("shared reports");
    for (int w=0;w<n;++w)
        if (pipe(commands[w]) || pipe(replies[w])) fail("pipe");
    for (int w=0;w<n;++w) {
        children[w]=fork();
        if (children[w]<0) fail("fork");
        if (!children[w]) worker(w,host);
    }
    for (int w=0;w<n;++w) {
        close(commands[w][0]);
        close(replies[w][1]);
    }
    for (int j=0;j<BLOCKS;++j) {
        Block *b=&schedule[j];
        release('P',0);
        wait_for('R');
        snapshot(b,0);
        b->start=ns();
        release('G',b->first);
        wait_for('D');
        b->finish=ns();
        snapshot(b,1);
    }
    release('F',0);
    for (int w=0;w<n;++w) {
        int status;
        if (waitpid(children[w],&status,0)!=children[w] || !WIFEXITED(status) ||
            WEXITSTATUS(status)) fail("reader exit");
        close(commands[w][1]);
        close(replies[w][0]);
    }
    print_group();
    if (munmap(reports,n*sizeof(Reader))) fail("unmap");
}

int main(int argc, char **argv) {
    const char *host=getenv("PGHOST");
    if (argc!=6 || !host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
        !strstr(host,"/.tmp/native/single/data") || !getenv("PGDATABASE") ||
        strcmp(getenv("PGDATABASE"),"btwork")) fail("local lab only");
    epoch=atoi(argv[1]);
    rank=atoi(argv[2]);
    if (epoch<0 || epoch>5 || rank<0 || rank>11) fail("parameters");
    alarm(240);
    CPU_ZERO(&allowed);
    if (sched_getaffinity(0,sizeof(allowed),&allowed) || CPU_COUNT(&allowed)!=6)
        fail("need six allowed guest CPUs");
    for (int i=0;i<2;++i)
        snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    printf("{\"source\":\"%s\",\"libpq\":%d,\"epoch\":%d,\"rank\":%d,\"cpus\":[",
           WIRE_SOURCE,PQlibVersion(),epoch,rank);
    int seen=0;
    for (int i=0;i<CPU_SETSIZE;++i)
        if (CPU_ISSET(i,&allowed)) printf("%s%d",seen++?",":"",i);
    printf("],\"groups\":[");
    for (int i=3;i<argc;++i) {
        if (i>3) putchar(',');
        n=atoi(argv[i]);
        group(host);
    }
    puts("]}");
    return 0;
}
