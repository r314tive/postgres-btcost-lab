/* Generated offline by fit.py on the training set only. */
#define K_THRESHOLD 6000
static const int k_table[3][3] = {
    {1887, 198, 0},
    {7008, 1887, 0},
    {7008, 7008, 632}
};
static inline int k_row(int n)
{
    return (n >= 640) + (n >= 896);
}
static inline bool k_worth_probe(int n)
{
    const int *row = k_table[k_row(n)];
    return n >= 384 && (row[0] >= K_THRESHOLD || row[1] >= K_THRESHOLD ||
                        row[2] >= K_THRESHOLD);
}
static inline int k_score(int u, int v)
{
    return k_table[k_row(u)][(v >= 17) + (v >= 129)];
}
