/* Replaces worker() in scaling/scale.c. Reader w belongs to client w % clients. */
#include <poll.h>
#include <errno.h>

typedef struct {
    PGconn *connection;
    Sample *sample;
    int keys[240];
    int row;
} Stream;

static void issue(Stream *stream, int arm) {
    Sample *s=stream->sample;
    if (s->sent!=s->done || s->sent>=calls || stream->row) fail("overlap");
    int key=stream->keys[s->sent];
    const char *args[]={codes[key],ver[key]};
    /* One small request. libpq flushes on send in blocking mode. */
    if (!PQsendQueryPrepared(stream->connection,names[arm],2,args,NULL,NULL,0))
        fail("send lookup");
    ++s->sent;
}

static int receive(Stream *stream, int arm) {
    PGconn *connection=stream->connection;
    Sample *s=stream->sample;
    if (s->sent!=s->done+1 || !PQconsumeInput(connection)) fail("read lookup");
    while (!PQisBusy(connection)) {
        PGresult *r=PQgetResult(connection);
        if (!r) {
            if (!stream->row || PQtransactionStatus(connection)!=PQTRANS_IDLE)
                fail("missing result");
            stream->row=0;
            if (++s->done==calls) {
                s->finish=ns();
                return 1;
            }
            issue(stream,arm);
            return 0;
        }
        int key=stream->keys[s->done];
        if (stream->row || PQresultStatus(r)!=PGRES_TUPLES_OK ||
            PQntuples(r)!=1 || PQnfields(r)!=4 ||
            strcmp(PQgetvalue(r,0,0),"1") || strcmp(PQgetvalue(r,0,1),codes[key]) ||
            strcmp(PQgetvalue(r,0,2),ver[key]) || strcmp(PQgetvalue(r,0,3),"x"))
            fail("wrong result");
        stream->row=1;
        PQclear(r);
    }
    return 0;
}

static void serve(Stream *streams, Block *b, int owner) {
    struct pollfd fds[4];
    int which[4], count=0;
    for (int i=0;i<4;++i) {
        int w=(b->first+i)%4;
        if (w%clients!=owner) continue;
        Stream *stream=&streams[w];
        int fd=PQsocket(stream->connection);
        if (fd<0) fail("socket");
        fds[count]=(struct pollfd){.fd=fd,.events=POLLIN};
        which[count++]=w;
        stream->sample->start=ns();
        issue(stream,b->arm);
    }
    if (count*clients!=4) fail("assignment");
    int active=count;
    while (active>0) {
        int ready=poll(fds,count,-1);
        if (ready<0 && errno==EINTR) continue;
        if (ready<=0) fail("poll");
        ++streams[owner].sample->polls;
        for (int i=0;i<count;++i) {
            if (!fds[i].revents) continue;
            if (fds[i].revents!=POLLIN) fail("socket events");
            if (receive(&streams[which[i]],b->arm)) {
                fds[i].fd=-1;
                --active;
            }
        }
    }
}

#ifndef LOOP_TEST
static void worker(int owner, const char *host) {
    PGconn *connections[4][2];
    int in=commands[owner][0], out=replies[owner][1];
    alarm(210);
    if (n!=4 || calls!=240 || modes!=2) fail("workload");
    for (int i=0;i<clients;++i) {
        close(commands[i][1]);
        close(replies[i][0]);
        if (i!=owner) {
            close(commands[i][0]);
            close(replies[i][1]);
        }
    }
    placement(owner,0);
    for (int w=owner;w<4;w+=clients)
        for (int m=0;m<2;++m)
            connections[w][m]=warm(w,&reports[w].session[m],host);
    for (int j=0;j<blocks;++j) {
        Block *b=&schedule[j];
        Stream streams[4];
        expect(in,'P');
        for (int w=owner;w<4;w+=clients) {
            Stream *stream=&streams[w];
            Sample *s=&reports[w].sample[j];
            db=connections[w][b->mode];
            app(b->arm);
            if (PQisnonblocking(db) || PQtransactionStatus(db)!=PQTRANS_IDLE)
                fail("socket state");
            stream->connection=db;
            stream->sample=s;
            stream->row=0;
            s->pid=PQbackendPID(db);
            for (int i=0;i<calls;++i) {
                stream->keys[i]=is_hot(b,w,i) ? 0 : 1;
                s->hot+=stream->keys[i]==0;
            }
        }
        send_token(out,'R');
        expect(in,'G');
        if (blocking) {
            Stream *stream=&streams[owner];
            Sample *s=stream->sample;
            s->start=ns();
            for (int i=0;i<calls;++i) {
                ++s->sent;
                bindrow(b->arm,stream->keys[i]);
                ++s->done;
            }
            s->finish=ns();
        } else {
            serve(streams,b,owner);
        }
        for (int w=owner;w<4;w+=clients) {
            Sample *s=streams[w].sample;
            if (s->sent!=calls || s->done!=calls || streams[w].row) fail("call count");
        }
        send_token(out,'D');
    }
    expect(in,'F');
    for (int w=owner;w<4;w+=clients)
        for (int m=0;m<2;++m) {
            db=connections[w][m];
            check_counts(&reports[w].session[m],1);
            disconnect();
            db=NULL;
        }
    _exit(0);
}
#endif
