#include <stdlib.h>
#include <stdint.h>
#ifdef _WIN32
__declspec(dllexport)
#endif
int plan(int n,int m,const int *input,int *output);
typedef struct {int id,u,v,w; int64_t score;} Edge;
static int compare(const void *a,const void *b){
 const Edge *x=a,*y=b;
 if(x->w!=y->w)return y->w-x->w;
 if(x->score!=y->score)return x->score>y->score?-1:1;
 return x->id-y->id;
}
static int root(int *p,int a){
 while(p[a]!=a){p[a]=p[p[a]];a=p[a];}
 return a;
}
int plan(int n,int m,const int *input,int *output){
 if(n<0||m<0||m>INT32_MAX/3)return -1;
 if(!m)return 0;
 int *d=calloc(n,sizeof(int)),*p=calloc(n,sizeof(int));
 Edge *e=calloc(m,sizeof(Edge));
 int rc=-1;
 if(!d||!p||!e)goto done;
 for(int i=0;i<n;i++)p[i]=i;
 for(int i=0;i<m;i++){
  int u=input[3*i],v=input[3*i+1],w=input[3*i+2];
  if(u<0||v<0||u>=n||v>=n||u==v||w<=0)goto done;
  e[i]=(Edge){i,u,v,w,0};d[u]++;d[v]++;
 }
 for(int i=0;i<m;i++)e[i].score=(int64_t)d[e[i].u]*d[e[i].v];
 qsort(e,m,sizeof(Edge),compare);
 for(int i=0;i<m;i++){
  int a=root(p,e[i].u),b=root(p,e[i].v);
  output[i]=a==b?e[i].id:~e[i].id;
  p[a]=b;
 }
 rc=0;
done:
 free(p);free(d);free(e);return rc;
}
