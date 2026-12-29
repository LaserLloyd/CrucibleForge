/* leastpatch pack (crucibleforge/gen/leastpatch.py), built and run by tools/build_leastpatch_bank.py.
   Exhaustive search over edit sets (replace / insert / delete one instruction) of a given tape.
   State = a + 16b + 256c, one per dial setting; every op is a 4096-entry table read from stdin.
   stdin: nops; nops*4096 table; out register 0..2; 16 start states; n, tape (op indices); frozen block from, to (0 0 = none); K; nt, targets (16 values each)
   Levels 0..K are enumerated completely, one after another. No pruning, no merging.
   stdout per target: best level (-1 none), number of edit scripts at it, shortest result length at it, tail-only flag, result tape */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>
typedef uint16_t u16;
static int fa,fb,m,n,K,nt,outr,tape[40],lvl; static u16 T[32][4096],suf[41][4096],st0[16];
static uint64_t *tg; static int *best,*len_,*tail_,(*wit)[48],*wl; static int64_t *cnt; static int *tt; static size_t th=1;
static struct {int pos,kind,op;} E[8];
static uint64_t bm[1024]; /* which first-four outputs occur among the targets: a cheap first test per tape */
static uint64_t h64(uint64_t x){x^=x>>33;x*=0xff51afd7ed558ccdULL;x^=x>>33;x*=0xc4ceb9fe1a85ec53ULL;return x^(x>>33);}
static int emit(int *o,int ne){int L=0,e=0; for(int i=0;i<=n;i++){int gone=0; while(e<ne&&E[e].pos==i){ if(E[e].kind==0)o[L++]=E[e].op; else {gone=1; if(E[e].kind==1)o[L++]=E[e].op;} e++;} if(i<n&&!gone)o[L++]=tape[i];} return L;}
static inline void final(const u16*s,int next,int ne){
  const u16*F=suf[next]; uint64_t v=(uint64_t)F[s[0]]<<12|F[s[1]]<<8|F[s[2]]<<4|F[s[3]]; if(!(bm[v>>6]>>(v&63)&1))return; for(int x=4;x<16;x++) v=v<<4|F[s[x]];
  size_t k=h64(v)&(th-1); while(tt[k]){int q=tt[k]-1; if(tg[q]==v){ if(best[q]>=0&&best[q]<ne)return;
      int L=n; for(int i=0;i<ne;i++) L+=E[i].kind==0?1:E[i].kind==2?-1:0;
      if(best[q]<0){best[q]=ne;len_[q]=L;wl[q]=emit(wit[q],ne);} if(L<len_[q])len_[q]=L;
      cnt[q]++; if(ne==0||E[0].pos>=n-ne)tail_[q]=1; return;} k=(k+1)&(th-1);} }
static void rec(const u16*s0,int i,int e){
  u16 s[16],r[16]; memcpy(s,s0,32); int last=(e==lvl-1);
  for(int j=i;j<=n;j++){
    E[e].pos=j;
    int fz=j>=fa&&j<fb, in=j>fa&&j<fb; /* frozen block fa..fb-1: no replace or delete in it, no insert between its instructions */
    if(j<n&&!fz){E[e].kind=2; if(last)final(s,j+1,lvl); else rec(s,j+1,e+1);}
    for(int o=0;o<m;o++){ for(int x=0;x<16;x++)r[x]=T[o][s[x]]; E[e].op=o;
      if(!in){E[e].kind=0; if(last)final(r,j,lvl); else rec(r,j,e+1);}
      if(j<n&&!fz&&o!=tape[j]){E[e].kind=1; if(last)final(r,j+1,lvl); else rec(r,j+1,e+1);} }
    if(j<n) for(int x=0;x<16;x++)s[x]=T[tape[j]][s[x]];
  }}
#define RD(v) {int t_; if(scanf("%d",&t_)!=1)return 1; v=t_;}
int main(void){
  RD(m) for(int o=0;o<m;o++)for(int s=0;s<4096;s++)RD(T[o][s]) RD(outr) for(int x=0;x<16;x++)RD(st0[x])
  RD(n) for(int i=0;i<n;i++)RD(tape[i]) RD(fa) RD(fb) RD(K) RD(nt)
  tg=calloc(nt,8);best=malloc(nt*4);len_=calloc(nt,4);tail_=calloc(nt,4);wit=calloc(nt,sizeof*wit);wl=calloc(nt,4);cnt=calloc(nt,8);
  while(th<(size_t)nt*4)th<<=1; tt=calloc(th,4);
  for(int i=0;i<nt;i++){best[i]=-1; for(int x=0;x<16;x++){int v;RD(v) tg[i]=tg[i]<<4|v;} size_t k=h64(tg[i])&(th-1); while(tt[k])k=(k+1)&(th-1); tt[k]=i+1; bm[tg[i]>>54]|=1ULL<<((tg[i]>>48)&63);}
  for(int s=0;s<4096;s++)suf[n][s]=(s>>(4*outr))&15;
  for(int i=n-1;i>=0;i--)for(int s=0;s<4096;s++)suf[i][s]=suf[i+1][T[tape[i]][s]];
  final(st0,0,0); for(lvl=1;lvl<=K;lvl++)rec(st0,0,0);
  for(int i=0;i<nt;i++){printf("%d %" PRId64 " %d %d",best[i],cnt[i],len_[i],tail_[i]); if(best[i]>=0)for(int j=0;j<wl[i];j++)printf(" %d",wit[i][j]); printf("\n");}
  return 0;}
