/* Exercise the same issue/receive loop without sockets or PostgreSQL. */
#include <assert.h>
#include <poll.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { int sent, done, polls, start, finish; } Sample;
typedef struct { int first, arm; } Block;
typedef struct { int w, active, key, read, round, sent; } PGconn;
typedef PGconn PGresult;

enum { PQTRANS_IDLE=1, PGRES_TUPLES_OK=2 };
static const char *names[]={"baseq","testq"}, *ver[]={"7","8"}, *codes[]={"a","b"};
static int calls=240, clients, tick, steps, partial, received;
static const char *fault;

static void fail(const char *msg) {
    fprintf(stderr,"%s\n",msg);
    exit(3);
}
static int ns(void) { return ++tick; }
static int PQsocket(PGconn *c) { return c->w; }

static int test_poll(struct pollfd *set, nfds_t n, int timeout) {
    assert(timeout==-1 && ++steps<10000);
    if (steps==1) {
        errno=EINTR;
        return -1;
    }
    for (unsigned i=0;i<n;++i) set[i].revents=0;
    /* Serve the last socket first, including its last result. */
    for (unsigned i=n;i>0;--i) {
        struct pollfd *f=&set[i-1];
        if (f->fd<0) continue;
        assert(f->events==POLLIN);
        f->revents=!strcmp(fault,"close") ? POLLHUP : POLLIN;
        return 1;
    }
    abort();
}

static int PQsendQueryPrepared(PGconn *c, const char *name, int n, const char **v,
                               void *lengths, void *formats, int binary) {
    assert(!c->active && !c->read && n==2 && !lengths && !formats && !binary);
    assert(name==names[partial]);
    c->key=(c->sent+c->w)%2;
    assert(v[0]==codes[c->key] && v[1]==ver[c->key]);
    ++c->sent;
    c->active=1;
    c->round=0;
    return strcmp(fault,"send")!=0;
}
static int PQconsumeInput(PGconn *c) {
    assert(c->active);
    ++c->round;
    return strcmp(fault,"disconnect")!=0;
}
static int PQisBusy(PGconn *c) {
    return partial && c->round<=1+c->read;
}
static PGresult *PQgetResult(PGconn *c) {
    if ((!c->read && strcmp(fault,"missing")) || !strcmp(fault,"twice")) {
        ++c->read;
        return c;
    }
    c->read=c->active=0;
    ++received;
    return NULL;
}
static int PQtransactionStatus(PGconn *c) {
    assert(!c->active);
    return !strcmp(fault,"busy") ? 0 : PQTRANS_IDLE;
}
static int PQresultStatus(PGresult *r) {
    assert(r->active);
    return !strcmp(fault,"cancel") ? 0 : PGRES_TUPLES_OK;
}
static int PQntuples(PGresult *r) { return r->active; }
static int PQnfields(PGresult *r) { return r->active*4; }
static const char *PQgetvalue(PGresult *r, int row, int field) {
    assert(!row && field>=0 && field<4);
    const char *v[]={"1",codes[r->key],ver[r->key],"x"};
    return field==1 && !strcmp(fault,"wrong") ? "c" : v[field];
}
static void PQclear(PGresult *r) { assert(r->read==1); }

#define LOOP_TEST
#define poll test_poll
#include "poll.c"

int main(int argc, char **argv) {
    assert(argc==2);
    fault=argv[1];
    for (clients=1;clients<=4;clients*=2) {
        PGconn connections[4]={{0}};
        for (partial=0;partial<2;++partial) {
            Sample samples[4]={{0}};
            Stream streams[4];
            Block b={1,partial};
            for (int w=0;w<4;++w) {
                connections[w].w=w;
                streams[w]=(Stream){.sample=&samples[w],.connection=&connections[w]};
                for (int i=0;i<calls;++i) streams[w].keys[i]=(w+i)%2;
            }
            received=0;
            for (int owner=0;owner<clients;++owner) {
                steps=0;
                serve(streams,&b,owner);
                assert(samples[owner].polls==calls*(4/clients)*(partial ? 3 : 1));
            }
            assert(received==960);
            for (int w=0;w<4;++w) {
                Sample *s=&samples[w];
                assert(s->done==calls && s->sent==calls && !streams[w].row);
                assert(s->finish>s->start && !connections[w].active);
                assert(connections[w].sent==(partial+1)*calls);
                if (w>=clients) assert(!s->polls);
            }
            if (clients==1)
                assert(samples[0].finish<samples[3].finish && samples[3].finish<samples[2].finish
                       && samples[2].finish<samples[1].finish);
        }
    }
    return 0;
}
