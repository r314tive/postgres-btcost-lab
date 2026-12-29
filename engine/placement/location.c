/* Replaces the placement and snapshot functions in scaling/scale.c. */
static int selected(int w, int i, int backend) {
    int k=(i+2*CPUs-(epoch+rank)%CPUs)%CPUs;
    switch (policy) {
    case WIDE:
    case FREE:    return 1;
    case FOUR:    return k<4;
    case ONE:
    case TOGETHER:return k==w;
    case APART:   return k==backend;
    case ACROSS:  return k==(w+backend)%4;
    case HALF:    return k==((backend && w>=2) ? 5-w : w);
    default:      fail("placement code"); return 0;
    }
}

static void placement(int w, pid_t pid) {
    cpu_set_t want, got;
    CPU_ZERO(&want);
    CPU_ZERO(&got);
    for (int i=0;i<CPUs;++i)
        if (selected(w,i,pid!=0)) CPU_SET(cpu[i],&want);
    if (sched_setaffinity(pid,sizeof(want),&want) ||
        sched_getaffinity(pid,sizeof(got),&got) || !CPU_EQUAL(&got,&want))
        fail("session affinity");
}

static FILE *status_file(pid_t pid, const char *entry) {
    char filename[64];
    snprintf(filename,sizeof(filename),"/proc/%d/%s",(int)pid,entry);
    FILE *f=fopen(filename,"r");
    if (!f) fail("process status");
    return f;
}

static uint64_t migrations(pid_t pid) {
    char line[256];
    uint64_t value=0;
    int seen=0;
    FILE *f=status_file(pid,"sched");
    while (fgets(line,sizeof(line),f)) {
        if (sscanf(line,"se.nr_migrations : %" SCNu64,&value)==1) {
            seen=1;
            break;
        }
    }
    if (fclose(f) || !seen) fail("migration count");
    return value;
}

static uint64_t last_cpu(pid_t pid) {
    /* Field 2 is the command name in parentheses. It can contain spaces. */
    char line[4096], *save=NULL, *field;
    uint64_t value=0;
    FILE *f=status_file(pid,"stat");
    if (!fgets(line,sizeof(line),f) || fclose(f)) fail("stat");
    field=strrchr(line,')');
    if (!field) fail("command name");
    field=strtok_r(field+1," ",&save);
    for (int i=3;i<39 && field;++i) field=strtok_r(NULL," ",&save);
    if (!field || sscanf(field,"%" SCNu64,&value)!=1) fail("last CPU");
    return value;
}

static void snapshot(Block *b, int after) {
    uint64_t start=ns();
    for (int w=0;w<n;++w) {
        for (int j=0;j<2;++j) {
            uint64_t *v=b->stats[w], now[4];
            pid_t pid=j ? reports[w].session[b->mode].pid : children[w];
            FILE *f=status_file(pid,"schedstat");
            if (fscanf(f,"%" SCNu64 " %" SCNu64 " %" SCNu64,
                       &now[0],&now[1],&now[2])!=3 || fclose(f)) fail("schedstat");
            now[3]=migrations(pid);
            v[8+2*after+j]=last_cpu(pid);
            for (int k=0;k<4;++k) {
                uint64_t *item=&v[k==3 ? 6+j : 3*j+k];
                if (after && now[k]<*item) fail("counter went backwards");
                *item=after ? now[k]-*item : now[k];
            }
        }
    }
    b->monitoring+=ns()-start;
}
