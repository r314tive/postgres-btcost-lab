/* Four positions for two unprivileged loops in a disposable Linux guest.
 * There is no PostgreSQL connection in this parent. Start the processes
 * after the readers have connected and stop them after four blocks. */
#include <signal.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>

enum { OFF, SPARE, AB, CD };
static int rotation;
static const int sequence[4]={OFF,SPARE,CD,AB};

typedef struct {
    pid_t pid;
    int cpu;
    clockid_t timer;
    uint64_t stamp, elapsed[4], total;
} Job;

typedef struct {
    int position;
    uint64_t opened, closed, brackets[4];
    Job jobs[2];
} Background;

static Background bg[4];

static void busy(int target, pid_t parent, int fd) {
    cpu_set_t set;
    struct sched_param low={.sched_priority=0};
    volatile uint64_t tick=0;
    if (signal(SIGALRM,SIG_DFL)==SIG_ERR || signal(SIGTERM,SIG_DFL)==SIG_ERR) _exit(16);
    alarm(20);
    if (prctl(PR_SET_PDEATHSIG,SIGKILL,0,0,0) || getppid()!=parent) _exit(17);
    CPU_ZERO(&set);
    CPU_SET(target,&set);
    if (sched_setaffinity(0,sizeof(set),&set) ||
        syscall(SYS_sched_setscheduler,0,SCHED_IDLE,&low)) _exit(18);
    send_token(fd,'I');
    close(fd);
    uint64_t deadline=ns()+20000000000ULL;
    do {
        for (int v=0;v<65536;++v) ++tick;
    } while (ns()<deadline);
    _exit(20);
}

static void check_job(Job *j) {
    cpu_set_t actual,expected;
    CPU_ZERO(&expected);
    CPU_ZERO(&actual);
    CPU_SET(j->cpu,&expected);
    if (j->pid<=1 || sched_getaffinity(j->pid,sizeof(actual),&actual) ||
        !CPU_EQUAL(&actual,&expected) ||
        syscall(SYS_sched_getscheduler,j->pid)!=SCHED_IDLE) fail("loop scheduling");
}

static void launch_jobs(Background *g, int pair) {
    const int first[]={0,4,0,2};
    const int pin=(policy>=TOGETHER && policy<=APART);
    g->opened=ns();
    g->position=pin ? (sequence[pair]+rank+rotation)%4 : OFF;
    if (g->position!=OFF) {
        pid_t parent=getpid();
        for (int i=0;i<2;++i) {
            Job *j=&g->jobs[i];
            int ready[2];
            j->cpu=cpu[(epoch+rank+first[g->position]+i)%CPUs];
            if (pipe(ready)) fail("loop pipe");
            j->pid=fork();
            if (j->pid<0) fail("loop fork");
            if (!j->pid) {
                close(ready[0]);
                busy(j->cpu,parent,ready[1]);
                _exit(19);
            }
            close(ready[1]);
            expect(ready[0],'I');
            close(ready[0]);
            check_job(j);
            if (clock_getcpuclockid(j->pid,&j->timer)) fail("loop clock");
        }
    }
    /* Leave the same pause before the first block in every position. */
    struct timespec pause={.tv_nsec=3000000};
    if (nanosleep(&pause,NULL)) fail("pause");
}

static void sample_jobs(Background *g, int index, int after) {
    if (g->position==OFF) return;
    if (!after) g->brackets[index]=ns();
    for (int i=0;i<2;++i) {
        Job *j=&g->jobs[i];
        struct timespec t;
        if (clock_gettime(j->timer,&t)) fail("loop time");
        uint64_t now=(uint64_t)t.tv_sec*1000000000+t.tv_nsec;
        if (!after) j->stamp=now;
        else {
            if (now<j->stamp) fail("loop clock reversed");
            j->elapsed[index]=now-j->stamp;
        }
    }
    if (after) g->brackets[index]=ns()-g->brackets[index];
}

static uint64_t us(struct timeval t) {
    return (uint64_t)t.tv_sec*1000000+t.tv_usec;
}

static void stop_jobs(Background *g) {
    if (g->position!=OFF) {
        for (int i=0;i<2;++i) {
            Job *j=&g->jobs[i];
            check_job(j);
            if (kill(j->pid,SIGTERM)) fail("stop loop");
            int status;
            struct rusage usage;
            if (wait4(j->pid,&status,0,&usage)!=j->pid ||
                !WIFSIGNALED(status) || WTERMSIG(status)!=SIGTERM) fail("loop exit");
            j->total=us(usage.ru_utime)+us(usage.ru_stime);
        }
    }
    g->closed=ns();
}

static void print_jobs(void) {
    printf("],\"background\":[");
    for (int k=0;k<4;++k) {
        Background *g=&bg[k];
        printf("%s{\"position\":%d,\"window_ns\":%" PRIu64 ",\"brackets_ns\":[",
               k?",":"",g->position,g->closed-g->opened);
        for (int v=0;v<4;++v) printf("%s%" PRIu64,v?",":"",g->brackets[v]);
        printf("],\"jobs\":[");
        if (g->position!=OFF) for (int i=0;i<2;++i) {
            Job *j=&g->jobs[i];
            printf("%s{\"pid\":%d,\"cpu\":%d,\"policy\":%d,\"total_us\":%" PRIu64 ",\"cpu_ns\":[",
                   i?",":"",(int)j->pid,j->cpu,SCHED_IDLE,j->total);
            for (int v=0;v<4;++v) printf("%s%" PRIu64,v?",":"",j->elapsed[v]);
            printf("]}");
        }
        printf("]}");
    }
}
