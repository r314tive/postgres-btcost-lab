/* Lab-only speculation. Zero disables accounting. A negative value means
 * the caller must destroy this tentative scan instead of returning rows.
 * Count starts of primitive searches and forward hops between leaves. This
 * does not bound internal-page visits, elapsed time or buffer accesses. */
static inline bool
bt_lab_stop(BTScanOpaque so)
{
	if (likely(so->lab_steps == 0))
		return false;
	if (so->lab_steps > 1)
	{
		so->lab_steps--;
		return false;
	}
	so->lab_steps = -1;
	return true;
}
