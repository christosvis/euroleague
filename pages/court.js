// Shared by every page that draws a court. The build puts it in place of the COURT mark.
// Needs D with the output of shotmaps.report. Escaping is the page's job.
const P=D.players,T=D.teams,Z=D.zones,S=[];
for(const[rd,h,a,v]of D.games)for(let i=0;i<v.length;i+=3){const w=v[i+1],home=w&2;S.push({x:(v[i]%D.wide-100)*D.step,y:(Math.floor(v[i]/D.wide)-20)*D.step,m:w&1,z:w>>2,p:v[i+2],t:home?h:a,o:home?a:h,rd})}
for(const s of S){s.v=Z[s.z][1];s.pts=s.m*s.v}
// hexagons, flat side up, in centimetres
const Q=3**.5,cell=(x,y,R)=>{const q=(Q/3*x-y/3)/R,r=2/3*y/R,s=-q-r;let a=Math.round(q),b=Math.round(r),c=Math.round(s);const i=Math.abs(a-q),j=Math.abs(b-r),k=Math.abs(c-s);if(i>j&&i>k)a=-b-c;else if(j>k)b=-a-c;return a+','+b};
const bins=(a,R)=>{const m=new Map;for(const s of a){if(s.y>950)continue;const k=cell(s.x,s.y,R),b=m.get(k)||[0,0];b[0]++;b[1]+=s.pts;m.set(k,b)}return m};
const hex=(x,y,r)=>[0,1,2,3,4,5].map(i=>{const a=Math.PI/3*i+Math.PI/6;return(x+r*Math.cos(a)).toFixed(0)+','+(y+r*Math.sin(a)).toFixed(0)}).join(' ');
const PS=[.8,1,1.2,1.4],DS=[-.25,-.08,.08,.25],lv=(v,s)=>s.filter(x=>v>=x).length;
const lines=`<g fill="none" stroke="var(--ink)" stroke-width="5" pointer-events="none"><path d="M-750 960V-157.5H750V960M-245 -157.5V422.5H245V-157.5M-180 422.5A180 180 0 0 0 180 422.5M-660 -157.5V141.7A675 675 0 0 0 660 141.7V-157.5M-125 0A125 125 0 0 0 125 0M-90 -37.5H90"/><circle r="22.5"/></g>`;
// Hexagons for the shots in `mine`. `all` is the league to compare with, or null when `mine` is the league.
const hexMap=(mine,all,R,few,diff)=>{const b=bins(mine,R),l=all?bins(all,R):b,ns=[...b.values()].map(v=>v[0]).sort((x,y)=>x-y),big=Math.max(few*1.5,ns[Math.floor(ns.length*.85)]||1);let o='';
for(const[k,[n,pts]]of b){if(!all&&n<3)continue;const[a,r]=k.split(',').map(Number),x=-R*Q*(a+r/2),y=R*1.5*r,v=pts/n,L=l.get(k),d=v-L[1]/L[0],ok=n>=few,c=diff?lv(d,DS):lv(v,PS);o+=`<polygon points="${hex(x,y,R*.94*Math.min(1,.32+.68*Math.sqrt(n/big)))}" fill="var(--${!ok?'few':(diff?'d':'p')+c})" data-t="${n} shot${n===1?'':'s'}, ${v.toFixed(2)} points each${!all?'':`<br>League from here: ${(L[1]/L[0]).toFixed(2)}`}${ok?'':'<br>Too few shots to judge'}"/>`;
if(diff&&ok&&c<2)o+=`<path d="M${(x-16).toFixed(0)} ${y.toFixed(0)}h32" stroke="var(--ink)" stroke-width="6" pointer-events="none"/>`}return o};
