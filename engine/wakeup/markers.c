/* Exchange one message before the first timestamp and one after the last.
 * A recorder in a disposable guest owns the trace instance. */
static void boundary(const Block *b, int after) {
    if (b->mode!=EVEN || b->arm!=1 || b->pair!=2 ||
        (policy!=TOGETHER && policy!=HALF && policy!=ACROSS &&
         policy!=ONE && policy!=APART))
        return;

    FILE *f=fopen("/run/btwake/request","w");
    if (!f || fprintf(f,"%d %d %d %d %" PRIu64 " %" PRIu64 "\n",
                      after,(int)getpid(),rank,policy,
                      after ? b->start : 0,after ? b->finish : 0)<0 ||
        fclose(f))
        fail("trace request");
    f=fopen("/run/btwake/reply","r");
    if (!f || fgetc(f)!='K' || fclose(f))
        fail("trace reply");
}
