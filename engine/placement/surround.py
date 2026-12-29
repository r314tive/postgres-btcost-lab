"""Read the counter before the first CPU sample and after the second."""
import make_client


def program():
    source = make_client.program()
    old = b"""            now[3]=migrations(pid);
            v[8+2*after+j]=last_cpu(pid);"""
    new = b"""            /* Bracket both CPU readings with the migration counter. */
            if (!after) now[3]=migrations(pid);
            v[8+2*after+j]=last_cpu(pid);
            if (after) now[3]=migrations(pid);"""
    if source.count(old)!=1:
        raise ValueError("unexpected snapshot")
    return source.replace(old,new)
