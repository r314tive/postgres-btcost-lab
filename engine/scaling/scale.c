/* Synchronous libpq clients on a disposable, local Workbench cluster.
 * Fork before connecting. The parent timestamps the whole block. */
#define _GNU_SOURCE
#define main original_benchmark_main
#include "wire.c"
#undef main
#include <inttypes.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

enum { WIDTH, PIN, STARTUP };
enum { WIDE, FOUR, PAIRED, TWO, LONG, PLAIN };
enum { EVEN, PACKED, ONLY8, ONLY7 };
enum { MAX_READERS=12, MAX_MODES=4, MAX_BLOCKS=4*R, CPUs=6 };

typedef struct {
    int pid, counts[2][2][2];
    char plans[2][8192];
} Session;

typedef struct {
    int hot, pid;
    uint64_t start, finish;
} Sample;

typedef struct {
    Session session[MAX_MODES];
    Sample sample[MAX_BLOCKS];
} Reader;

typedef struct {
    int mode, arm, pair, hot, first;
    uint64_t start, finish, monitoring;
    uint64_t stats[MAX_READERS][6];
} Block;

static int profile, epoch, rank, n, calls, modes, blocks, policy, cpu[CPUs];
static int commands[MAX_READERS][2], replies[MAX_READERS][2];
static pid_t children[MAX_READERS];
static Reader *reports;
static Block schedule[MAX_BLOCKS];

static void send_token(int fd, char token) {
    if (write(fd,&token,1)!=1) fail("send");
}

static void expect(int fd, char token) {
    char v;
    if (read(fd,&v,1)!=1 || v!=token) fail("barrier");
}

static void notify_all(char token, int first) {
    for (int i=0;i<n;++i) send_token(commands[(first+i)%n][1],token);
}

static void wait_all(char token) {
    for (int w=0;w<n;++w) expect(replies[w][0],token);
}

static void choose_cpus(void) {
    cpu_set_t out;
    int seen=0;
    CPU_ZERO(&out);
    if (sched_getaffinity(0,sizeof(out),&out)) fail("CPU set");
    for (int i=0;i<CPU_SETSIZE && seen<CPUs;++i)
        if (CPU_ISSET(i,&out)) cpu[seen++]=i;
    if (seen!=CPUs) fail("need six allowed guest CPUs");
}

static int selected(int w, int i) {
    int k=(i+2*CPUs-(epoch+rank)%CPUs)%CPUs;
    if (policy==PAIRED) return k==w;
    if (policy==FOUR) return k<4;
    if (policy==TWO) return k<2;
    return 1;
}

static void placement(int w, pid_t pid) {
    cpu_set_t want, got;
    CPU_ZERO(&want);
    CPU_ZERO(&got);
    for (int i=0;i<CPUs;++i)
        if (selected(w,i)) CPU_SET(cpu[i],&want);
    if (sched_setaffinity(pid,sizeof(want),&want) ||
        sched_getaffinity(pid,sizeof(got),&got) || !CPU_EQUAL(&got,&want))
        fail("session affinity");
}

static void counters_for(pid_t pid, uint64_t *v) {
    char filename[64];
    snprintf(filename,sizeof(filename),"/proc/%d/schedstat",(int)pid);
    FILE *f=fopen(filename,"r");
    if (!f || fscanf(f,"%" SCNu64 " %" SCNu64 " %" SCNu64,
                     &v[0],&v[1],&v[2])!=3 || fclose(f))
        fail("schedstat");
}

static void snapshot(Block *b, int after) {
    if (profile==STARTUP || policy==PLAIN) return;
    uint64_t start=ns();
    for (int w=0;w<n;++w) {
        uint64_t v[6];
        counters_for(children[w],v);
        counters_for(reports[w].session[b->mode].pid,v+3);
        for (int i=0;i<6;++i) {
            uint64_t *item=&b->stats[w][i];
            if (after && v[i]<*item) fail("counter went backwards");
            *item=after ? v[i]-*item : v[i];
        }
    }
    b->monitoring+=ns()-start;
}

static void app(int arm) {
    ok(PQexec(db,arm ? "SET application_name='btprobe'" :
                       "SET application_name='btmemory'"));
}

static void connect_local(const char *host) {
    db=PQconnectdb("application_name=btprobe connect_timeout=3");
    if (PQstatus(db)!=CONNECTION_OK || strcmp(PQhost(db),host) ||
        strcmp(PQdb(db),"btwork") || PQbackendPID(db)<=0) fail("local connection");
}

static void prepare_statement(int a) {
    ok(PQprepare(db,names[a],"SELECT * FROM acct WHERE code=$1 AND ver=$2",2,NULL));
}

static void check_counts(Session *s, int after) {
    PGresult *r=query("SELECT name,generic_plans,custom_plans "
                      "FROM pg_prepared_statements ORDER BY name",2,3);
    for (int a=0;a<2;++a) {
        int *v=s->counts[after][a];
        v[0]=atoi(PQgetvalue(r,a,1));
        v[1]=atoi(PQgetvalue(r,a,2));
        if (strcmp(PQgetvalue(r,a,0),names[a]) ||
            v[0]!=WARM+1-5+after*calls*(R/2) || v[1]!=5)
            fail("plan counts");
    }
    PQclear(r);
}

static PGconn *warm(int w, Session *s, const char *host) {
    connect_local(host);
    PGresult *r=query("SELECT current_setting('data_directory'),pg_backend_pid(),"
                      "current_setting('plan_cache_mode')",1,3);
    s->pid=PQbackendPID(db);
    if (strcmp(PQgetvalue(r,0,0),host) || atoi(PQgetvalue(r,0,1))!=s->pid ||
        strcmp(PQgetvalue(r,0,2),"auto")) fail("cluster identity");
    PQclear(r);
    /* Only the backend of this worker's own connection in this lab. */
    placement(w,s->pid);
    for (int a=0;a<2;++a) {
        char cmd[384];
        app(a);
        prepare_statement(a);
        for (int i=0;i<WARM;++i) bindrow(a,i%2);
        snprintf(cmd,sizeof(cmd),
                 "EXPLAIN (ANALYZE, TIMING OFF, BUFFERS OFF, COSTS OFF, SUMMARY OFF, FORMAT JSON) "
                 "EXECUTE %s('%s',7)",names[a],codes[0]);
        r=query(cmd,1,1);
        if ((size_t)PQgetlength(r,0,0)>=sizeof(s->plans[a])) fail("plan length");
        strcpy(s->plans[a],PQgetvalue(r,0,0));
        PQclear(r);
    }
    check_counts(s,0);
    return db;
}

static void disconnect(void) {
    ok(PQexec(db,"DEALLOCATE ALL"));
    PQfinish(db);
    db=NULL;
}

static int is_hot(Block *b, int w, int i) {
    int pos=(w+n-b->hot)%n;
    int phase=(i+pos+b->pair)%4;
    switch (b->mode) {
    case ONLY7: return 1;
    case ONLY8: return 0;
    case EVEN: return phase==0;
    default: {
        /* Fill complete queues first. A partial queue has 1, 2 or 3
         * lookups on key 7 in every four. With n=1 this equals EVEN. */
        int q=n-4*pos;
        return q==2 ? phase%2==0 : phase<q;
    }
    }
}

static void worker(int w, const char *host) {
    PGconn *connections[MAX_MODES];
    int in=commands[w][0], out=replies[w][1];
    Reader *mine=&reports[w];
    alarm(210);
    for (int i=0;i<n;++i) {
        close(commands[i][1]);
        close(replies[i][0]);
        if (i!=w) {
            close(commands[i][0]);
            close(replies[i][1]);
        }
    }
    placement(w,0);
    if (profile!=STARTUP)
        for (int m=0;m<modes;++m) connections[m]=warm(w,&mine->session[m],host);
    for (int j=0;j<blocks;++j) {
        int keys[960];
        Block *b=&schedule[j];
        Sample *s=&mine->sample[j];
        expect(in,'P');
        if (profile!=STARTUP) {
            db=connections[b->mode];
            app(b->arm);
            s->pid=PQbackendPID(db);
        }
        for (int i=0;i<calls;++i) {
            keys[i]=is_hot(b,w,i) ? 0 : 1;
            s->hot+=keys[i]==0;
        }
        send_token(out,'R');
        expect(in,'G');
        s->start=ns();
        if (profile==STARTUP) {
            connect_local(host);
            s->pid=PQbackendPID(db);
            prepare_statement(1);
        }
        for (int i=0;i<calls;++i) bindrow(b->arm,keys[i]);
        if (profile==STARTUP) disconnect();
        s->finish=ns();
        send_token(out,'D');
    }
    expect(in,'F');
    if (profile!=STARTUP) {
        for (int m=0;m<modes;++m) {
            db=connections[m];
            check_counts(&mine->session[m],1);
            disconnect();
        }
    }
    _exit(0);
}

static void print_session(Session *s) {
    printf("{\"pid\":%d,\"plans\":[",s->pid);
    for (int a=0;a<2;++a) {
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

static void print_group(int code) {
    printf("{\"code\":%d,\"n\":%d,\"calls\":%d,\"workers\":[",code,n,calls);
    for (int w=0;w<n;++w) {
        int count=0;
        printf("%s{\"pid\":%d,\"cpus\":[",w?",":"",(int)children[w]);
        for (int i=0;i<CPUs;++i)
            if (selected(w,i)) printf("%s%d",count++?",":"",cpu[i]);
        printf("],\"sessions\":[");
        if (profile!=STARTUP)
            for (int m=0;m<modes;++m) {
                if (m) putchar(',');
                print_session(&reports[w].session[m]);
            }
        printf("]}");
    }
    printf("],\"blocks\":[");
    for (int j=0;j<blocks;++j) {
        Block *b=&schedule[j];
        printf("%s[%d,%d,%d,%d,%d,%" PRIu64 ",%" PRIu64,
               j?",":"",b->mode,b->arm,b->pair,b->hot,b->first,
               b->finish-b->start,b->monitoring);
        for (int w=0;w<n;++w) {
            Sample *s=&reports[w].sample[j];
            printf(",[%d,%" PRIu64 ",%" PRIu64 ",%d",s->hot,
                   s->start-b->start,s->finish-b->start,s->pid);
            if (b->monitoring)
                for (int i=0;i<6;++i) printf(",%" PRIu64,b->stats[w][i]);
            putchar(']');
        }
        putchar(']');
    }
    printf("]}");
}

static void group(int code, const char *host) {
    policy=profile==PIN ? code : WIDE;
    n=profile==PIN ? 4 : code;
    modes=profile==WIDTH ? 4 : 2;
    blocks=modes*(profile==STARTUP ? 4 : R);
    if (n<1 || n>MAX_READERS || 240%n || policy<0 || policy>PLAIN)
        fail("invalid group");
    calls=(policy==LONG ? 3840 : 960)/n;
    if (calls>960 || calls%4 || blocks>MAX_BLOCKS) fail("size");
    memset(schedule,0,sizeof(schedule));
    for (int j=0;j<blocks;++j) {
        Block *b=&schedule[j];
        int step=j/modes;
        b->mode=(step+j%modes+rank+epoch)%modes;
        b->arm=profile==STARTUP ? 1 : order[step]^((rank+epoch)%2);
        b->pair=profile==STARTUP ? step : step/2;
        b->hot=(rank+2*epoch+b->pair)%n;
        b->first=(2*rank+5*epoch+3*b->pair)%n;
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
    for (int j=0;j<blocks;++j) {
        Block *b=&schedule[j];
        notify_all('P',0);
        wait_all('R');
        snapshot(b,0);
        b->start=ns();
        notify_all('G',b->first);
        wait_all('D');
        b->finish=ns();
        snapshot(b,1);
    }
    notify_all('F',0);
    for (int w=0;w<n;++w) {
        int status;
        if (waitpid(children[w],&status,0)!=children[w] || !WIFEXITED(status) ||
            WEXITSTATUS(status)) fail("reader exit");
        close(commands[w][1]);
        close(replies[w][0]);
    }
    print_group(code);
    if (munmap(reports,n*sizeof(Reader))) fail("unmap");
}

int main(int argc, char **argv) {
    const char *host=getenv("PGHOST");
    if (argc<5 || !host || host[0]!='/' || !strstr(host,"bt-workbench-") ||
        !strstr(host,"/.tmp/native/single/data") || !getenv("PGDATABASE") ||
        strcmp(getenv("PGDATABASE"),"btwork")) fail("local lab only");
    profile=atoi(argv[1]);
    epoch=atoi(argv[2]);
    rank=atoi(argv[3]);
    if (profile<0 || profile>STARTUP || epoch<0 || epoch>5 || rank<0 || rank>11)
        fail("parameters");
    alarm(240);
    choose_cpus();
    for (int i=0;i<2;++i)
        snprintf(codes[i],sizeof(codes[i]),"account-code-with-long-name-%040d",7+i);
    printf("{\"source\":\"%s\",\"libpq\":%d,\"profile\":%d,\"epoch\":%d,"
           "\"rank\":%d,\"cpus\":[",WIRE_SOURCE,PQlibVersion(),profile,epoch,rank);
    for (int i=0;i<CPUs;++i) printf("%s%d",i?",":"",cpu[i]);
    printf("],\"groups\":[");
    for (int i=4;i<argc;++i) {
        if (i>4) putchar(',');
        group(atoi(argv[i]),host);
    }
    puts("]}");
    return 0;
}
