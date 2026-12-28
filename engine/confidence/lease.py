from pathlib import Path
src=Path(__file__).parent
ex=(src/'memoryexec.c').read_text()
i=ex.index('static void\nlab_select')
ex=ex[:i]+(src/'lease.inc').read_text()+ex[i:]
ex=ex.replace('	s->tids = k_first(s->u, estate, s, trace);','''	if (k_touch(s, false))
	{
		s->chosen = lab_open(s, true);
		s->why = "bounded reuse V";
		return;
	}
	s->tids = k_first(s->u, estate, s, trace);''')
ex=ex.replace('''if (TupIsNull(slot) && s->chosen == s->v &&
			s->v->iss_Instrument->nsearches > 4)
			k_backoff(s);''','''if (TupIsNull(slot) && s->chosen == s->v && s->vtids > 0)
		{
			if (s->v->iss_Instrument->nsearches > 4)
				k_backoff(s);
			else if (s->v->iss_Instrument->nsearches <= 2 &&
					 s->tids >= 896 && s->vtids <= 16)
				(void) k_touch(s, true);
		}''')
assert 'bounded reuse V' in ex and 'k_touch(s, true)' in ex
(src/'leaseexec.c').write_bytes(ex.encode())
build=(src/'memory.sh').read_text().replace('kmemory','klease').replace('memoryexec.c','leaseexec.c')
(src/'lease.sh').write_bytes(build.encode())
