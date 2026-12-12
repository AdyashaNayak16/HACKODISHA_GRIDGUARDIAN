/* HERO: WebGL expanding-circle background on the opening page */
/* hero expanding-circle shader */
(()=>{const c=$("#fx"),gl=c.getContext("webgl");if(!gl)return;
const sh=(t,q)=>{const o=gl.createShader(t);gl.shaderSource(o,q);gl.compileShader(o);return o},pr=gl.createProgram();
gl.attachShader(pr,sh(gl.VERTEX_SHADER,"attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}"));
gl.attachShader(pr,sh(gl.FRAGMENT_SHADER,`precision mediump float;uniform vec2 R;uniform float T;
float pf(float s){return smoothstep(.04,.6,s)*(1.-smoothstep(.8,.82,s));}
void main(){vec2 p=(gl_FragCoord.xy-.5*R)/R.y,c=vec2(.35,0.);
float e=1.-pow(1.-T,3.),rad=mix(.06,1.15,e),d=length(p-c),w=clamp(d/rad,0.,1.);
float life=smoothstep(0.,.1,T)*(1.-smoothstep(.6,1.,T)),m=smoothstep(1.15,.35,d/rad)*life;
float u=(p.x+p.y)*9.+3.*m*w;vec3 o=vec3(.09,0.,-.09)*(.4+m*1.6);
vec3 v=vec3(pf(fract(u+o.r)),pf(fract(u+o.g)),pf(fract(u+o.b)));
float A=(.09+.62*m)*(.4+.6*smoothstep(1.5,.1,d));
gl_FragColor=vec4(vec3(.02,.02,.025)+v*A,1.);}`));gl.linkProgram(pr);gl.useProgram(pr);
gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
const l=gl.getAttribLocation(pr,"a");gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,2,gl.FLOAT,false,0,0);
const uR=gl.getUniformLocation(pr,"R"),uT=gl.getUniformLocation(pr,"T");
const size=()=>{const k=Math.min(devicePixelRatio||1,1.5)*.75;c.width=innerWidth*k;c.height=innerHeight*k;gl.viewport(0,0,c.width,c.height)};size();addEventListener("resize",size);
const still=matchMedia("(prefers-reduced-motion:reduce)").matches,t0=performance.now();
const f=n=>{if(!hero.classList.contains("up")){gl.uniform2f(uR,c.width,c.height);gl.uniform1f(uT,still?.38:((n-t0)/7000)%1);gl.drawArrays(gl.TRIANGLES,0,3)}if(!still)requestAnimationFrame(f)};requestAnimationFrame(f)})();
