/* leastpatch pack, built and run by tools/build_leastpatch_bank.py.
   Every program of exactly L instructions is tried; among those that give the wanted 16 numbers, the fewest edits from the given tape.
   With L = the shortest length possible, this shows whether a shortest from-nothing program lies within reach of the given tape.
   stdin: nops; nops*4096 table; 16 start states; n, tape (op indices); L; 16 wanted values.  stdout: fewest edits, or 99 if no such program. */
#include <stdio.h>
#include <stdint.h>
typedef uint16_t u16;
static int m,n,L,tape[40],want[16],p[40],best=99; static u16 T[32][4096];
static int lev(void){int d[41]; for(int j=0;j<=L;j++)d[j]=j; for(int i=1;i<=n;i++){int diag=d[0]; d[0]=i; for(int j=1;j<=L;j++){int up=d[j],v=diag+(tape[i-1]!=p[j-1]); if(up+1<v)v=up+1; if(d[j-1]+1<v)v=d[j-1]+1; diag=up; d[j]=v;}} return d[L];}
static void rec(const u16*s,int i){
  if(i==L-1){ for(int o=0;o<m;o++){int x=0; while(x<16&&(T[o][s[x]]&15)==want[x])x++; if(x==16){p[i]=o; int v=lev(); if(v<best)best=v;}} return; }
  u16 r[16]; for(int o=0;o<m;o++){ for(int x=0;x<16;x++)r[x]=T[o][s[x]]; p[i]=o; rec(r,i+1); } }
#define RD(v) {int t_; if(scanf("%d",&t_)!=1)return 1; v=t_;}
int main(void){ u16 st[16]; RD(m) for(int o=0;o<m;o++)for(int s=0;s<4096;s++)RD(T[o][s]) for(int x=0;x<16;x++)RD(st[x])
  RD(n) for(int i=0;i<n;i++)RD(tape[i]) RD(L) for(int x=0;x<16;x++)RD(want[x])
  rec(st,0); printf("%d\n",best); return 0; }
