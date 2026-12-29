/* Exhaustive shortest-tape search for the shorttape pack (crucibleforge/gen/shorttape.py).
   Built and run by tools/build_shorttape_bank.py, which writes ops.h (apply, START, OUT) for one machine.
   BFS over the state of a 3-wheel 4-bit machine on all 16 inputs at once, equal states merged.
   stdin: nops, op ids; stored depth, state cap, ntargets; target vectors (16 hex digits each, first input first).
   out: "exhaustive N", then per target: depth and witness op numbers (-1 = not found). */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>
typedef struct { uint64_t a,b,c; } S;
#include "ops.h"
static uint64_t h64(uint64_t x){x^=x>>33;x*=0xff51afd7ed558ccdULL;x^=x>>33;x*=0xc4ceb9fe1a85ec53ULL;return x^(x>>33);}
int main(void){
  int nops,ops[32],D,nt; if(scanf("%d",&nops)!=1)return 1; for(int i=0;i<nops;i++)if(scanf("%d",&ops[i])!=1)return 1;
  int64_t cap; if(scanf("%d %" SCNd64 " %d",&D,&cap,&nt)!=3)return 1;
  uint64_t *tg=malloc(nt*8); int *td=malloc(nt*sizeof(int)); uint32_t *tp=malloc(nt*4); unsigned char *to=malloc(nt);
  size_t th=1; while(th<(size_t)nt*4)th<<=1; int *tt=calloc(th,sizeof(int));
  for(int i=0;i<nt;i++){if(scanf("%" SCNx64,&tg[i])!=1)return 1; td[i]=-1; size_t k=h64(tg[i])&(th-1); while(tt[k])k=(k+1)&(th-1); tt[k]=i+1;}
  S *st=malloc(cap*sizeof(S)); uint32_t *par=malloc(cap*4); unsigned char *pop=malloc(cap);
  size_t hs=1; while(hs<(size_t)cap*3/2)hs<<=1; uint32_t *ht=calloc(hs,4);
  S s0=START;
  long n=1; st[0]=s0; par[0]=0; pop[0]=255;
  #define CHECK(v,d,p,o) { size_t k=h64(OUT(v))&(th-1); while(tt[k]){int q_=tt[k]-1; if(tg[q_]==OUT(v) && td[q_]<0){td[q_]=d;tp[q_]=p;to[q_]=o;} k=(k+1)&(th-1);} }
  CHECK(s0,0,0,255)
  long lo=0,hi=1; int done=0,d;
  for(d=1; d<=D+1; d++){
    int last=(d==D+1);
    for(long i=lo;i<hi;i++) for(int j=0;j<nops;j++){
      S v=apply(ops[j],st[i]);
      if(last){CHECK(v,d,(uint32_t)i,j) continue;}
      size_t k=h64(v.a^h64(v.b^h64(v.c)))&(hs-1); int dup=0;
      while(ht[k]){S*w=&st[ht[k]-1]; if(w->a==v.a&&w->b==v.b&&w->c==v.c){dup=1;break;} k=(k+1)&(hs-1);}
      if(dup)continue;
      if(n>=cap){fprintf(stderr,"cap at depth %d\n",d); goto out;}
      st[n]=v;par[n]=i;pop[n]=j;ht[k]=n+1; CHECK(v,d,(uint32_t)i,j) n++;
    }
    done=d; fprintf(stderr,"depth %d states %ld\n",d,n-hi);
    lo=hi; hi=n;
  }
 out:
  printf("exhaustive %d\n",done);
  for(int i=0;i<nt;i++){
    if(td[i]<0||td[i]>done){printf("-1\n");continue;}
    int path[64],L=0; if(td[i]>0){path[L++]=to[i]; uint32_t p=tp[i]; while(p){path[L++]=pop[p];p=par[p];}}
    printf("%d",td[i]); for(int q=L-1;q>=0;q--)printf(" %d",path[q]); printf("\n");
  }
  return 0;
}
