/* Isolated session-only measurement hooks. No data or query texts are saved. */
#include "postgres.h"
#include "fmgr.h"
#include "executor/executor.h"
#include "utils/builtins.h"
#include <time.h>
#include <sys/resource.h>

PG_MODULE_MAGIC;
PG_FUNCTION_INFO_V1(bt_phase_read);
void _PG_init(void);

static ExecutorStart_hook_type prev_start;
static ExecutorRun_hook_type prev_run;
static ExecutorFinish_hook_type prev_finish;
static ExecutorEnd_hook_type prev_end;
static uint64 phase[4];
static uint64 starts;
static uint64 ends;
static uint64 previous_cpu;
static long previous_switches;

static uint64
ticks(clockid_t clock)
{
	struct timespec t;
	if (clock_gettime(clock, &t) != 0)
		elog(ERROR, "failed to access measurement clock");
	return (uint64) t.tv_sec * 1000000000 + t.tv_nsec;
}
static bool
relevant(QueryDesc *q)
{
	Plan *p;
	if (!q->plannedstmt || q->operation != CMD_SELECT)
		return false;
	p = q->plannedstmt->planTree;
	return p && (IsA(p, IndexScan) || IsA(p, CustomScan));
}
static void
start_hook(QueryDesc *q, int flags)
{
	bool measure = relevant(q);
	uint64 t = measure ? ticks(CLOCK_MONOTONIC) : 0;
	if (prev_start) prev_start(q, flags);
	else standard_ExecutorStart(q, flags);
	if (measure) {
		phase[0] += ticks(CLOCK_MONOTONIC)-t;
		starts++;
	}
}
static void
run_hook(QueryDesc *q, ScanDirection dir, uint64 count)
{
	bool measure = relevant(q);
	uint64 t = measure ? ticks(CLOCK_MONOTONIC) : 0;
	if (prev_run) prev_run(q,dir,count);
	else standard_ExecutorRun(q,dir,count);
	if (measure) phase[1] += ticks(CLOCK_MONOTONIC)-t;
}
static void
finish_hook(QueryDesc *q)
{
	bool measure = relevant(q);
	uint64 t = measure ? ticks(CLOCK_MONOTONIC) : 0;
	if (prev_finish) prev_finish(q);
	else standard_ExecutorFinish(q);
	if (measure) phase[2] += ticks(CLOCK_MONOTONIC)-t;
}
static void
end_hook(QueryDesc *q)
{
	bool measure = relevant(q);
	uint64 t = measure ? ticks(CLOCK_MONOTONIC) : 0;
	if (prev_end) prev_end(q);
	else standard_ExecutorEnd(q);
	if (measure) {
		phase[3] += ticks(CLOCK_MONOTONIC)-t;
		ends++;
	}
}
void
_PG_init(void)
{
	prev_start = ExecutorStart_hook;
	prev_run = ExecutorRun_hook;
	prev_finish = ExecutorFinish_hook;
	prev_end = ExecutorEnd_hook;
	ExecutorStart_hook = start_hook;
	ExecutorRun_hook = run_hook;
	ExecutorFinish_hook = finish_hook;
	ExecutorEnd_hook = end_hook;
}
Datum
bt_phase_read(PG_FUNCTION_ARGS)
{
	uint64 cpu = ticks(CLOCK_PROCESS_CPUTIME_ID);
	struct rusage ru;
	char *result;
	if (getrusage(RUSAGE_SELF, &ru) != 0)
		elog(ERROR, "process counters unavailable");
	result = psprintf("[" UINT64_FORMAT "," UINT64_FORMAT "," UINT64_FORMAT "," UINT64_FORMAT "," UINT64_FORMAT "," UINT64_FORMAT "," UINT64_FORMAT ",%ld]",
					  starts, ends, phase[0],phase[1],phase[2],phase[3],
					  cpu-previous_cpu, ru.ru_nvcsw-previous_switches);
	previous_cpu = cpu;
	previous_switches = ru.ru_nvcsw;
	MemSet(phase, 0, sizeof(phase));
	starts = ends = 0;
	PG_RETURN_TEXT_P(cstring_to_text(result));
}
