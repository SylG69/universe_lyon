shader_type spatial;
#include "n.gdshaderinc"
varying vec3 wp;
void vertex(){wp=(MODEL_MATRIX*vec4(VERTEX,1.)).xyz;}
float wave(vec2 p){float t=TIME;return fbm(vec3(p*.35+vec2(t*.15,t*.05),t*.12))*.30+fbm(vec3(p*1.3-vec2(t*.2,0),t*.3))*.07;}
void fragment(){
 float dist=length(VERTEX);float e=max(.15,dist*.004);
 float c=wave(wp.xz),x=wave(wp.xz+vec2(e,0)),z=wave(wp.xz+vec2(0,e));
 vec3 n=normalize(vec3(-(x-c)/e*.55,1.,-(z-c)/e*.55));
 NORMAL=normalize((VIEW_MATRIX*vec4(n,0.)).xyz);
 float fr=pow(1.-clamp(dot(NORMAL,VIEW),0.,1.),5.);
 ALBEDO=mix(vec3(.018,.045,.040),vec3(.01,.02,.025),fr);ROUGHNESS=.05;SPECULAR=.6;
}
