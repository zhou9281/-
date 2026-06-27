/**
 * 智能日程管家 — 前端 V2.1
 */
var API = "";  // 使用相对路径，手机访问时自动适配 IP
var WEEKDAYS = ["周一","周二","周三","周四","周五","周六","周日"];
function shortName(name){if(!name)return"";return name.length>18?name.substring(0,17)+"…":name;}
var BLOCKS = [[1,2,"第1-2节"],[3,4,"第3-4节"],[5,6,"第5-6节"],[7,8,"第7-8节"],[9,10,"第9-10节"],[11,11,"第11节"]];

// ── 状态 ────────────────────────────────────────
var token = localStorage.getItem("token") || "";
var semesters = [], activeSemesterId = null, viewWeek = 1, totalWeeks = 18;
var semesterStartDate = null;  // "2026-03-09"
var displayTimeRange = {start:"08:00",end:"24:00"};
var periodSchedule = {};
var events = [], courseList = [];

// ── 保守取色：课程名哈希 → 浅色粉彩调色板 ────────
var PALETTE = ["#FFEACD","#FFD5E1","#E9F8F6","#EFF4E0","#FCDED3","#E8DFF5","#D5F0F5","#FDE8D0","#DFF0D8","#F9E4F0","#D4E8F0","#FCE8D5","#E0F0E8","#F5E0D0","#D8ECF3"];
function nameToColor(name){
  if(!name)return PALETTE[0];
  var h=0;for(var i=0;i<name.length;i++)h=((h<<5)-h)+name.charCodeAt(i);
  return PALETTE[Math.abs(h)%PALETTE.length];
}
function darkenColor(hex){
  // 把浅色加深 ~40% 用于文字色，保持可读性
  var r=parseInt(hex.slice(1,3),16),g=parseInt(hex.slice(3,5),16),b=parseInt(hex.slice(5,7),16);
  r=Math.max(0,Math.floor(r*0.45));g=Math.max(0,Math.floor(g*0.45));b=Math.max(0,Math.floor(b*0.45));
  return "rgb("+r+","+g+","+b+")";
}
var nameColorCache = {};   // name → color
var idColorCache = {};     // course_id → color (for task events with null course_name)
var importPreviewData = null, confirmCallback = null;

// 课程管理暂存
var stagedCourses = null;     // 深拷贝的课程列表
var originalCourses = null;   // 原始快照（用于回滚）
var stagedOps = [];           // [{action, url, body, reverseUrl, reverseMethod, reverseBody}]

// ── 辅助 ────────────────────────────────────────
function $(s){return document.querySelector(s);}
function authHeaders(){var h={"Content-Type":"application/json"};if(token)h["Authorization"]="Bearer "+token;return h;}

async function api(url, opts){
  opts = opts || {}; opts.headers = opts.headers || authHeaders();
  var res = await fetch(API+url, opts);
  if(res.status===401){showLoginModal();throw new Error("请重新登录");}
  return res;
}

// ── 启动 ────────────────────────────────────────
function init(){
  bindEvents();
  if(token){showLoggedInUI();loadSemesters();}
}

// ── 事件绑定 ────────────────────────────────────
function bindEvents(){
  $("#btn-login").onclick=showLoginModal;
  $("#btn-close-login").onclick=hideLoginModal;
  $("#btn-logout").onclick=logout;
  $("#btn-submit-login").onclick=doLogin;
  $("#btn-close-detail").onclick=function(){$("#detail-modal").classList.add("hidden");};
  $("#semester-select").onchange=onSemesterChange;
  $("#login-pass").onkeydown=function(e){if(e.key==="Enter")doLogin();};

  $("#btn-week-prev").onclick=function(){changeWeek(viewWeek-1);};
  $("#btn-week-next").onclick=function(){changeWeek(viewWeek+1);};
  $("#week-select").onchange=function(){changeWeek(parseInt($("#week-select").value));};

  $("#btn-new-semester").onclick=function(){$("#semester-modal").classList.remove("hidden");$("#sem-start").value=new Date().toISOString().slice(0,10);$("#sem-error").classList.add("hidden");};
  $("#btn-close-semester").onclick=function(){$("#semester-modal").classList.add("hidden");};
  $("#btn-submit-semester").onclick=createSemester;

  $("#btn-delete-semester").onclick=function(){
    var sem=semesters.find(function(s){return s.id===activeSemesterId;});
    if(!sem)return;
    showConfirm("删除学期","确定删除「"+sem.name+"」吗？该学期下所有课程和任务将被永久删除。",async function(){
      var res=await api("/semesters/"+sem.id,{method:"DELETE"});
      if(res.ok)await loadSemesters();
    });
  };

  $("#btn-import").onclick=openImportModal;
  $("#btn-close-import").onclick=closeImportModal;
  $("#btn-submit-import").onclick=doImportPreview;
  $("#btn-confirm-import").onclick=doImportSave;

  $("#btn-manage").onclick=openManagePanel;

  $("#btn-confirm-yes").onclick=async function(){if(confirmCallback){await confirmCallback();}$("#confirm-modal").classList.add("hidden");confirmCallback=null;};
  $("#btn-confirm-no").onclick=function(){$("#confirm-modal").classList.add("hidden");confirmCallback=null;};
}

function showConfirm(title,msg,cb){$("#confirm-title").textContent=title;$("#confirm-msg").textContent=msg;confirmCallback=cb;$("#confirm-modal").classList.remove("hidden");}

// ── 登录 ────────────────────────────────────────
function showLoginModal(){$("#login-modal").classList.remove("hidden");$("#login-error").classList.add("hidden");$("#login-email").value="";$("#login-pass").value="";}
function hideLoginModal(){$("#login-modal").classList.add("hidden");}
async function doLogin(){
  var email=$("#login-email").value.trim(),password=$("#login-pass").value;
  if(!email||!password){$("#login-error").textContent="请填写邮箱和密码";$("#login-error").classList.remove("hidden");return;}
  var res=await fetch(API+"/auth/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:email,password:password})});
  if(res.status===401)res=await fetch(API+"/auth/register",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:email,password:password})});
  if(!res.ok){try{$("#login-error").textContent=(await res.json()).detail;}catch(e){$("#login-error").textContent="操作失败";}$("#login-error").classList.remove("hidden");return;}
  token=(await res.json()).access_token;localStorage.setItem("token",token);hideLoginModal();showLoggedInUI();await loadSemesters();
}
function logout(){
  token="";semesters=[];events=[];courseList=[];nameColorCache={};idColorCache={};localStorage.removeItem("token");
  ["user-info","btn-logout","btn-new-semester","btn-import","btn-manage","btn-delete-semester"].forEach(function(id){$("#"+id).classList.add("hidden");});
  $("#btn-login").classList.remove("hidden");
  $("#semester-select").innerHTML='<option value="">请先登录并选择学期</option>';
  $("#calendar-grid").innerHTML='<div class="loading">请先登录</div>';$("#legend").innerHTML="";
}
function showLoggedInUI(){
  $("#btn-login").classList.add("hidden");$("#user-info").classList.remove("hidden");$("#btn-logout").classList.remove("hidden");
  $("#btn-new-semester").classList.remove("hidden");$("#btn-import").classList.remove("hidden");
  $("#btn-manage").classList.remove("hidden");$("#btn-delete-semester").classList.remove("hidden");
  try{var p=JSON.parse(atob(token.split(".")[1]));$("#user-info").textContent="用户 #"+p.sub;}catch(e){}
}

// ── 学期 ────────────────────────────────────────
async function loadSemesters(){
  var res=await api("/semesters");if(!res.ok)return;
  semesters=(await res.json()).semesters;
  var sel=$("#semester-select");
  if(!semesters.length){sel.innerHTML='<option value="">暂无学期</option>';$("#calendar-grid").innerHTML='<div class="loading">暂无学期，请创建</div>';return;}
  sel.innerHTML=semesters.map(function(s){return'<option value="'+s.id+'"'+(s.is_active?' selected':'')+'>'+s.name+'（'+s.current_week+'/'+s.total_weeks+'周）</option>';}).join("");
  var active=semesters.find(function(s){return s.is_active;})||semesters[0];
  activeSemesterId=active.id;sel.value=activeSemesterId;totalWeeks=active.total_weeks;viewWeek=active.current_week;
  semesterStartDate=active.start_date;
  if(active.display_time_range)displayTimeRange=active.display_time_range;
  if(active.period_schedule)periodSchedule=active.period_schedule;
  buildWeekSelector();await loadAll(activeSemesterId);
}
async function onSemesterChange(){
  var id=parseInt($("#semester-select").value);if(!id)return;
  activeSemesterId=id;var sem=semesters.find(function(s){return s.id===id;});
  if(sem){totalWeeks=sem.total_weeks;viewWeek=sem.current_week;semesterStartDate=sem.start_date;if(sem.display_time_range)displayTimeRange=sem.display_time_range;if(sem.period_schedule)periodSchedule=sem.period_schedule;buildWeekSelector();}
  await loadAll(id);
}
function hasPrevSemester(){return !!findPrevSemester();}
function hasNextSemester(){return !!findNextSemester();}
function findPrevSemester(){
  var cur=semesters.find(function(s){return s.id===activeSemesterId;});if(!cur)return null;
  return semesters.filter(function(s){return s.start_date<cur.start_date&&s.semester_type!=="break";}).sort(function(a,b){return b.start_date.localeCompare(a.start_date);})[0]||null;
}
function findNextSemester(){
  var cur=semesters.find(function(s){return s.id===activeSemesterId;});if(!cur)return null;
  return semesters.filter(function(s){return s.start_date>cur.start_date&&s.semester_type!=="break";}).sort(function(a,b){return a.start_date.localeCompare(b.start_date);})[0]||null;
}
function buildWeekSelector(){
  var sel=$("#week-select");sel.innerHTML="";
  var prev=findPrevSemester(),next=findNextSemester();
  if(prev){sel.innerHTML+='<option value="-2"'+(viewWeek===-2?' selected':'')+'>前2周</option><option value="-1"'+(viewWeek===-1?' selected':'')+'>前1周</option>';}
  for(var w=1;w<=totalWeeks;w++)sel.innerHTML+='<option value="'+w+'"'+(w===viewWeek?' selected':'')+'>第'+w+'周</option>';
  if(next){sel.innerHTML+='<option value="'+(totalWeeks+1)+'"'+(viewWeek===totalWeeks+1?' selected':'')+'>A1 后1周</option><option value="'+(totalWeeks+2)+'"'+(viewWeek===totalWeeks+2?' selected':'')+'>A2 后2周</option>';}
  updateWeekButtons();
}
function changeWeek(w){
  if(w<-2){var prev=findPrevSemester();if(prev){switchToSemester(prev.id,prev.total_weeks);}else{askExtend(-1);}return;}
  if(w>totalWeeks+2){var next=findNextSemester();if(next){switchToSemester(next.id,1);}else{askExtend(1);}return;}
  viewWeek=w;buildWeekSelector();updateWeekButtons();renderGrid();
}
function switchToSemester(semId, targetWeek){
  activeSemesterId=semId;$("#semester-select").value=semId;
  var sem=semesters.find(function(s){return s.id===semId;});
  if(sem){totalWeeks=sem.total_weeks;semesterStartDate=sem.start_date;if(sem.display_time_range)displayTimeRange=sem.display_time_range;if(sem.period_schedule)periodSchedule=sem.period_schedule;}
  viewWeek=targetWeek;loadAll(semId).then(function(){buildWeekSelector();});
}
function askExtend(dir){
  if(totalWeeks>=30){alert("已达到最大周数 (30周)");return;}
  showConfirm("延长学期","要延长当前学期 1 周吗？",async function(){
    await api("/semesters/"+activeSemesterId,{method:"PATCH",body:JSON.stringify({total_weeks:totalWeeks+1})});
    totalWeeks+=1;if(dir>0){viewWeek=totalWeeks;}else{viewWeek=1;}
    buildWeekSelector();renderGrid();
  });
}
function updateWeekButtons(){
  var prev=findPrevSemester(),next=findNextSemester();
  var minWeek=prev?-2:1;
  var maxWeek=next?totalWeeks+2:totalWeeks;
  $("#btn-week-prev").disabled=(viewWeek<=minWeek);
  $("#btn-week-next").disabled=(viewWeek>=maxWeek);
}

async function loadAll(semId){await Promise.all([loadCalendar(semId),loadCourseList(semId)]);renderGrid();renderLegend();}

async function loadCalendar(semId){
  var res=await api("/semesters/"+semId+"/calendar?buffer_weeks=2");
  events=(res.ok?(await res.json()).events:[])||[];
}
async function loadCourseList(semId){
  var res=await api("/courses?semester_id="+semId);
  if(!res.ok)return;
  courseList=(await res.json()).courses||[];
  courseList.forEach(function(c){var cl=nameToColor(c.name);nameColorCache[c.name]=cl;idColorCache[c.id]=cl;});
}

// ── 周过滤 ──────────────────────────────────────
function parseWeeks(s){if(!s)return[];s=s.replace(/，/g,",");var r=[];if(s.indexOf("-")>-1&&s.indexOf(",")===-1){var p=s.split("-");if(p.length===2)for(var i=parseInt(p[0]);i<=parseInt(p[1]);i++)r.push(i);return r;}s.split(",").forEach(function(x){var n=parseInt(x.trim());if(n)r.push(n);});return r;}
function weekDateRange(viewW){
  if(!semesterStartDate)return null;
  var mon=new Date(semesterStartDate+"T00:00:00");mon.setDate(mon.getDate()+(viewW-1)*7);
  var sun=new Date(mon);sun.setDate(mon.getDate()+6);
  return {start:mon,end:sun};
}
function isActive(ev,w){
  var dr=weekDateRange(w);if(!dr)return false;
  if(!ev.date)return false;
  var ed=new Date(ev.date+"T00:00:00");
  return ed>=dr.start&&ed<=dr.end;
}

// ── 时间线渲染 ──────────────────────────────────
function timeToMin(t){if(!t)return 0;var p=t.split(":");return parseInt(p[0])*60+parseInt(p[1]);}

function computeBlockStyle(startTime,endTime){
  var total=timeToMin(displayTimeRange.end)-timeToMin(displayTimeRange.start);
  if(total<=0)total=960;
  var top=timeToMin(startTime)-timeToMin(displayTimeRange.start);
  var h=timeToMin(endTime)-timeToMin(startTime);
  return {
    top:(Math.max(0,top)/total*100).toFixed(2)+"%",
    height:(Math.max(8,h)/total*100).toFixed(2)+"%"
  };
}

function renderGrid(){
  var grid=$("#calendar-grid");
  if(!events.length){grid.innerHTML='<div class="loading">暂无课程，请导入课表</div>';return;}

  var filtered=events.filter(function(ev){return isActive(ev,viewWeek);});

  // 计算本周日期
  var weekDates=[];
  if(semesterStartDate){
    var mon=new Date(semesterStartDate);mon.setDate(mon.getDate()+(viewWeek-1)*7);
    for(var i=0;i<7;i++){var d=new Date(mon);d.setDate(mon.getDate()+i);weekDates.push((d.getMonth()+1)+'/'+d.getDate());}
  }

  // 构建时间轴标签（每小时标记）
  var hours=[];
  var startH=parseInt(displayTimeRange.start.split(":")[0]);
  var endH=parseInt(displayTimeRange.end.split(":")[0]);
  for(var h=startH;h<=endH;h++)hours.push(h+":00");

  // 表头：今天用黑圆圈起来
  var today=new Date();var todayStr=today.getFullYear()+'-'+(today.getMonth()+1)+'-'+today.getDate();
  var html='<div class="grid-header" style="width:48px">时间</div>';
  WEEKDAYS.forEach(function(d,i){
    var dateStr=weekDates[i]||"";var isToday=false;
    if(semesterStartDate&&dateStr){
      var parts=dateStr.split("/");var m=parseInt(parts[0]),day=parseInt(parts[1]);
      var yr=today.getFullYear();if(m>today.getMonth()+1||(m===today.getMonth()+1&&day>today.getDate()))yr--;
      var cellDate=yr+'-'+m+'-'+day;
      if(cellDate===todayStr)isToday=true;
    }
    if(isToday){html+='<div class="grid-header" style="position:sticky;top:0">'+d+'<br><span class="today-dot">'+dateStr+'</span></div>';}
    else{html+='<div class="grid-header" style="position:sticky;top:0">'+d+'<br><span style="font-size:10px;font-weight:400;color:#6B7280">'+dateStr+'</span></div>';}
  });

  // 按 day 分组
  var dayEvents={};for(var d=1;d<=7;d++)dayEvents[d]=[];
  filtered.forEach(function(ev){if(ev.day_of_week)dayEvents[ev.day_of_week].push(ev);});

  // 左侧时间轴 + 每天一列，总共 8 列 (1 时间轴 + 7 天)
  // 时间轴高度 = 屏幕高度的 80%，至少 900px
  var hourPx=Math.max(56,Math.floor(window.innerHeight*0.8/(endH-startH)));
  var totalH=(endH-startH)*hourPx;
  html+='<div style="position:relative;height:'+totalH+'px" class="time-axis">';
  hours.forEach(function(hh){
    var topPx=(timeToMin(hh)-timeToMin(displayTimeRange.start))/60*hourPx;
    html+='<div style="position:absolute;top:'+topPx+'px;left:0;right:0;font-size:10px;color:#9CA3AF;text-align:right;padding-right:4px;border-top:1px solid #E5E7EB">'+hh+'</div>';
  });
  html+='</div>';

  // 每天一列
  for(var d=1;d<=7;d++){
    html+='<div style="position:relative;height:'+totalH+'px;border-left:1px solid #F3F4F6" class="day-column" data-day="'+d+'">';
    var events_d=dayEvents[d]||[];
    // 按开始时间排序
    events_d.sort(function(a,b){return timeToMin(a.start_time||"00:00")-timeToMin(b.start_time||"00:00");});
    events_d.forEach(function(ev){
      var st=ev.start_time||"08:00",et=ev.end_time||"09:40";
      var pos=computeBlockStyle(st,et);
      var name=ev.course_name||ev.title||"";
      var color=nameColorCache[name]||idColorCache[ev.course_id]||nameToColor(name);
      var label=ev.type==="task"?"["+(ev.task_type||"")+"] "+shortName(name):shortName(name);
      var isOffset=ev.type==="task"&&ev.start_time&&ev.end_time; // task with explicit time
      var offsetClass=isOffset?" chip-offset":"";
      html+='<div class="course-chip time-block'+offsetClass+'" style="position:absolute;top:'+pos.top+';height:'+pos.height+';left:2px;right:2px;background:'+color+';color:'+darkenColor(color)+'" data-ev-index="'+events.indexOf(ev)+'" data-start="'+st+'" data-end="'+et+'" onclick="event.stopPropagation();openBlockEditor(this,event)" onmouseenter="showTimeHint(this,event)" onmouseleave="hideTimeHint()">';
      html+='<span class="chip-name">'+label+'</span>';
      var sub=ev.teacher||"";if(ev.classroom)sub+=(sub?" · ":"")+ev.classroom;
      if(sub)html+='<span class="chip-detail">'+sub+'</span>';
      if(isOffset)html+='<span class="chip-detail" style="font-size:9px">'+st+'-'+et+'</span>';
      html+='</div>';
    });
    html+='</div>';
  }

  grid.innerHTML=html;

  // 悬停时间提示
  var hint=document.getElementById("time-hint");
  if(!hint){hint=document.createElement("div");hint.id="time-hint";hint.style.cssText="position:fixed;background:#1F2937;color:#fff;padding:2px 8px;border-radius:4px;font-size:11px;pointer-events:none;z-index:999;display:none";document.body.appendChild(hint);}
}
function showTimeHint(el,ev){var h=document.getElementById("time-hint");if(!h)return;var ds=el.dataset.start,de=el.dataset.end;if(ds&&de){h.textContent=ds+"-"+de;h.style.display="block";h.style.left=(ev.clientX+12)+"px";h.style.top=(ev.clientY-24)+"px";}}
function hideTimeHint(){var h=document.getElementById("time-hint");if(h)h.style.display="none";}

function renderLegend(){
  var seen={},html="";
  events.forEach(function(ev){var cn=ev.course_name;if(cn&&!seen[cn]){seen[cn]=true;html+='<span class="legend-item"><span class="legend-color" style="background:'+(nameColorCache[cn]||nameToColor(cn))+'"></span>'+cn+'</span>';}});
  $("#legend").innerHTML=html||'<span class="legend-item">暂无课程</span>';
}

// ── 块编辑器 ────────────────────────────────────
var blockEditTarget = null;

function openBlockEditor(chip, mouseEvent){
  var idx=parseInt(chip.dataset.evIndex);var ev=events[idx];if(!ev)return;
  var orig=JSON.parse(JSON.stringify(ev));
  var saved=localStorage.getItem("block_edit_"+ev.type+"_"+ev.id);
  if(saved){try{var se=JSON.parse(saved);if(se&&se.modified&&confirm("检测到未保存修改，是否恢复？")){Object.assign(ev,se.data);}}catch(e){}}
  blockEditTarget={ev:ev,original:orig,chip:chip};
  $("#block-overlay").classList.remove("hidden");
  var editor=$("#block-editor");editor.classList.remove("hidden");
  $("#be-title").textContent=(ev.type==="task"?"🔬 任务":"📅 课程")+" — "+(ev.course_name||ev.title||"");
  $("#be-btn-delete").onclick=function(){deleteBlock();};
  $("#block-editor-box").onclick=function(e){e.stopPropagation();}; // 点编辑器内部不关闭
  var h="";var isT=ev.type==="task";
  if(!isT){
    h+='<label class="field-label">课程名</label><input class="input" id="be-name" value="'+escHtml(ev.course_name||"")+'">';
    h+='<label class="field-label">教师</label><input class="input" id="be-teacher" value="'+escHtml(ev.teacher||"")+'">';
    h+='<div class="input-row"><select id="be-day">'+WEEKDAYS.map(function(d,j){return'<option value="'+(j+1)+'"'+(j+1===ev.day_of_week?' selected':'')+'>'+d+'</option>';}).join("")+'</select>';
    h+='<select id="be-ps">';for(var p=1;p<=12;p++)h+='<option value="'+p+'"'+(p===ev.period_start?' selected':'')+'>第'+p+'节</option>';h+='</select>';
    h+='<select id="be-pe">';for(var p=1;p<=12;p++)h+='<option value="'+p+'"'+(p===ev.period_end?' selected':'')+'>第'+p+'节</option>';h+='</select></div>';
    h+='<input class="input" id="be-room" placeholder="教室" value="'+escHtml(ev.classroom||"")+'">';
    h+='<input class="input" id="be-weeks" placeholder="周次 (如 1-16)" value="'+escHtml(ev.weeks||"")+'">';
  }else{
    h+='<label class="field-label">标题</label><input class="input" id="be-title" value="'+escHtml(ev.title||"")+'">';
    h+='<label class="field-label">类型</label><input class="input" id="be-task-type" value="'+escHtml(ev.task_type||"")+'">';
    h+='<div class="input-row"><select id="be-day">'+WEEKDAYS.map(function(d,j){return'<option value="'+(j+1)+'"'+(j+1===ev.day_of_week?' selected':'')+'>'+d+'</option>';}).join("")+'</select>';
    h+='<select id="be-ps">';for(var p=1;p<=12;p++)h+='<option value="'+p+'"'+(p===ev.period_start?' selected':'')+'>第'+p+'节</option>';h+='</select>';
    h+='<select id="be-pe">';for(var p=1;p<=12;p++)h+='<option value="'+p+'"'+(p===ev.period_end?' selected':'')+'>第'+p+'节</option>';h+='</select></div>';
    h+='<input class="input" id="be-room" placeholder="教室" value="'+escHtml(ev.classroom||"")+'">';
    h+='<input class="input" id="be-week" placeholder="周次" value="'+(ev.week_number||viewWeek)+'" type="number" min="1" max="52">';
    h+='<div class="input-row"><input class="input" id="be-stime" placeholder="开始 HH:MM" value="'+(ev.start_time||"")+'"><input class="input" id="be-etime" placeholder="结束 HH:MM" value="'+(ev.end_time||"")+'"></div>';
  }
  $("#be-body").innerHTML=h;
  positionEditor(chip);
}

function positionEditor(chip){
  var rect=chip.getBoundingClientRect();
  var vh=window.innerHeight,vw=window.innerWidth;
  var left=Math.max(8,Math.min(vw-270,rect.right-130));
  var top=rect.bottom+10+210>vh?Math.max(8,rect.top-215):rect.bottom+10;
  $("#block-editor").style.left=left+"px";$("#block-editor").style.top=top+"px";
}

function closeBlockEditor(save){
  if(save&&blockEditTarget&&hasBlockChanges())saveBlockEdit();
  else if(!save&&hasBlockChanges()){localStorage.setItem("block_edit_"+blockEditTarget.ev.type+"_"+blockEditTarget.ev.id,JSON.stringify({modified:Date.now(),data:blockEditTarget.ev}));}
  $("#block-editor").classList.add("hidden");$("#block-overlay").classList.add("hidden");blockEditTarget=null;
}

function hasBlockChanges(){
  if(!blockEditTarget)return false;var ev=blockEditTarget.ev;var isT=ev.type==="task";
  if(isT){return($("#be-title").value||"").trim()!==(ev.title||"")||($("#be-task-type").value||"").trim()!==(ev.task_type||"");}
  return($("#be-name").value||"").trim()!==(ev.course_name||"");
}

async function saveBlockEdit(){
  var ev=blockEditTarget.ev;if(!ev)return;var isT=ev.type==="task";
  if(isT){
    var body={};body.title=($("#be-title").value||"").trim();body.task_type=($("#be-task-type").value||"").trim();
    body.day_of_week=parseInt($("#be-day").value);body.period_start=parseInt($("#be-ps").value);body.period_end=parseInt($("#be-pe").value);
    body.classroom=($("#be-room").value||"").trim()||null;body.week_number=parseInt($("#be-week").value);
    var st=($("#be-stime").value||"").trim(),et=($("#be-etime").value||"").trim();
    if(st)body.start_time=st;if(et)body.end_time=et;
    if(ev.id>0){var res=await api("/tasks/"+ev.id,{method:"PATCH",body:body});if(res.ok){Object.assign(ev,body);localStorage.removeItem("block_edit_task_"+ev.id);}}
  }else{
    var body={};body.name=($("#be-name").value||"").trim();body.teacher=($("#be-teacher").value||"").trim()||null;
    body.day_of_week=parseInt($("#be-day").value);body.period_start=parseInt($("#be-ps").value);body.period_end=parseInt($("#be-pe").value);
    body.classroom=($("#be-room").value||"").trim()||null;body.weeks=($("#be-weeks").value||"").trim()||"1-18";
    if(ev.course_id>0){await api("/courses/"+ev.course_id,{method:"PATCH",body:{name:body.name,teacher:body.teacher}});}
    if(ev.id>0){var res=await api("/courses/"+ev.course_id+"/sessions/"+ev.id,{method:"PATCH",body:{day_of_week:body.day_of_week,period_start:body.period_start,period_end:body.period_end,classroom:body.classroom,weeks:body.weeks}});if(res.ok){Object.assign(ev,body);localStorage.removeItem("block_edit_session_"+ev.id);}}
  }
  await loadAll(activeSemesterId);
}

async function deleteBlock(){
  var ev=blockEditTarget.ev;if(!ev)return;
  if(!confirm("确定删除「"+(ev.course_name||ev.title||"")+"」吗？"))return;
  if(ev.type==="task"&&ev.id>0){await api("/tasks/"+ev.id,{method:"DELETE"});}
  else if(ev.id>0){await api("/courses/"+ev.course_id+"/sessions/"+ev.id,{method:"DELETE"});}
  closeBlockEditor(false);await loadAll(activeSemesterId);
}

// ── 课程详情弹窗（管理面板用）───────────────────
async function showCourseDetail(cid){
  var res=await api("/courses/"+cid);if(!res.ok)return;var c=await res.json();
  $("#detail-title").textContent=c.name+(c.teacher?" — "+c.teacher:"");
  var h='<p style="color:#6B7280;margin-bottom:12px">类型：'+(c.course_type||"必修课")+'</p>';
  if(c.sessions&&c.sessions.length){h+='<div class="detail-section"><h3>📅 上课时间</h3><table class="detail-table"><tr><th>星期</th><th>节次</th><th>教室</th><th>周次</th></tr>';c.sessions.forEach(function(s){h+='<tr><td>'+WEEKDAYS[s.day_of_week-1]+'</td><td>第'+s.period_start+'-'+s.period_end+'节</td><td>'+(s.classroom||"-")+'</td><td>'+s.weeks+'周</td></tr>';});h+='</table></div>';}
  if(c.tasks&&c.tasks.length){h+='<div class="detail-section"><h3>🔬 实验/研讨/考试</h3><table class="detail-table"><tr><th>名称</th><th>星期</th><th>节次</th><th>教室</th><th>周</th></tr>';c.tasks.forEach(function(t){h+='<tr><td>'+t.title+'</td><td>'+(t.day_of_week?WEEKDAYS[t.day_of_week-1]:"-")+'</td><td>'+(t.period_start?"第"+t.period_start+"-"+t.period_end+"节":"-")+'</td><td>'+(t.classroom||"-")+'</td><td>'+(t.week_number||"-")+'</td></tr>';});h+='</table></div>';}
  if(c.warnings&&c.warnings.length){h+='<div class="detail-section"><h3>⚠️ 时间冲突</h3>';c.warnings.forEach(function(w){h+='<div class="detail-warning">与「'+w.with_course_name+'」在 '+WEEKDAYS[w.day_of_week-1]+' 第'+w.period_start+'-'+w.period_end+'节 时间重叠</div>';});h+='</div>';}
  $("#detail-body").innerHTML=h;$("#detail-modal").classList.remove("hidden");
}

// ── 新建学期 ────────────────────────────────────
async function createSemester(){
  var name=$("#sem-name").value.trim(),type=$("#sem-type").value,start=$("#sem-start").value,weeks=parseInt($("#sem-weeks").value);
  if(!name||!start){$("#sem-error").textContent="请填写名称和起始日期";$("#sem-error").classList.remove("hidden");return;}
  var res=await api("/semesters",{method:"POST",body:JSON.stringify({name:name,semester_type:type,start_date:start,total_weeks:weeks})});
  if(!res.ok){$("#sem-error").textContent=(await res.json()).detail||"创建失败";$("#sem-error").classList.remove("hidden");return;}
  $("#semester-modal").classList.add("hidden");$("#sem-name").value="";await loadSemesters();
}

// ── 导入课表 ────────────────────────────────────
function openImportModal(){
  $("#import-modal").classList.remove("hidden");$("#import-status").classList.add("hidden");$("#import-error").classList.add("hidden");
  $("#btn-submit-import").classList.remove("hidden");$("#btn-confirm-import").classList.add("hidden");
  $("#import-preview").classList.add("hidden");$("#import-preview").innerHTML="";importPreviewData=null;$("#import-file").value="";
  $("#import-semester").innerHTML=semesters.map(function(s){return'<option value="'+s.id+'"'+(s.is_active?' selected':'')+'>'+s.name+'</option>';}).join("");
}
function closeImportModal(){$("#import-modal").classList.add("hidden");importPreviewData=null;}
async function doImportPreview(){
  var file=$("#import-file").files[0],semId=parseInt($("#import-semester").value);
  if(!file||!semId){$("#import-error").textContent="请选择学期和文件";$("#import-error").classList.remove("hidden");return;}
  $("#import-status").textContent="解析中…";$("#import-status").classList.remove("hidden");$("#import-error").classList.add("hidden");
  var form=new FormData();form.append("file",file);form.append("semester_id",semId);
  var res=await fetch(API+"/courses/import/preview",{method:"POST",headers:{Authorization:"Bearer "+token},body:form});
  var data=await res.json();
  if(!res.ok){$("#import-error").textContent=data.detail||"解析失败";$("#import-error").classList.remove("hidden");$("#import-status").classList.add("hidden");return;}
  importPreviewData=data;
  $("#import-status").textContent="解析完成："+data.courses.length+" 门课程，"+data.total_parsed+" 个时间段。点击展开详情：";
  var ph="";data.courses.forEach(function(cg,i){
    var tasks=cg.sessions.filter(function(s){return s.task_type;}),regs=cg.sessions.filter(function(s){return !s.task_type;});
    ph+='<div class="preview-row" onclick="togglePreviewDetail('+i+')"><span class="preview-name">'+(i+1)+'. '+escHtml(cg.course_name)+'</span><span class="preview-meta">'+(cg.teacher||"")+' 理论×'+regs.length+(tasks.length?' 任务×'+tasks.length:'')+'</span></div>';
    ph+='<div class="preview-detail hidden" id="prev-detail-'+i+'"><table>';
    cg.sessions.forEach(function(s){ph+='<tr><td>'+WEEKDAYS[s.day_of_week-1]+'</td><td>第'+s.period_start+'-'+s.period_end+'节</td><td>'+(s.classroom||"-")+'</td><td>'+s.weeks+'周</td><td>'+(s.task_type?"["+s.task_type+"]":"")+'</td></tr>';});
    ph+='</table></div>';
  });
  $("#import-preview").innerHTML=ph;$("#import-preview").classList.remove("hidden");
  $("#btn-submit-import").classList.add("hidden");$("#btn-confirm-import").classList.remove("hidden");
}
function togglePreviewDetail(i){var el=$("#prev-detail-"+i);if(el)el.classList.toggle("hidden");}
async function doImportSave(){
  if(!importPreviewData)return;$("#import-status").textContent="保存中…";
  var semId=parseInt($("#import-semester").value);
  var ct=importPreviewData.courses.map(function(c){return{course_name:c.course_name,course_type:null,color:null};});
  var res=await api("/courses/import/save",{method:"POST",body:JSON.stringify({semester_id:semId,conflict_resolutions:{},dedup_resolutions:{},course_types:ct,courses:importPreviewData.courses})});
  var data=await res.json();
  if(!res.ok){$("#import-error").textContent=data.detail||"保存失败";$("#import-error").classList.remove("hidden");return;}
  closeImportModal();await loadAll(activeSemesterId);
}

// ── 课程管理（暂存模式）─────────────────────────
async function openManagePanel(){
  // 加载最新数据
  await loadCourseList(activeSemesterId);
  var courses=[];
  for(var i=0;i<courseList.length;i++){var res=await api("/courses/"+courseList[i].id);if(res.ok)courses.push(await res.json());}
  // 深拷贝
  originalCourses=JSON.parse(JSON.stringify(courses));
  stagedCourses=JSON.parse(JSON.stringify(courses));
  stagedOps=[];
  $("#manage-panel").classList.remove("hidden");$("#calendar-view").classList.add("hidden");
  renderManagePanel();

  // 检查是否有未提交的修改（上次失败遗留）
  var saved=localStorage.getItem("staged_changes_"+activeSemesterId);
  if(saved){try{var sc=JSON.parse(saved);if(sc&&sc.length){if(confirm("检测到上次未保存的修改，是否恢复？")){stagedCourses=sc;renderManagePanel();}}}catch(e){}}
}

function closeManagePanel(discard){
  if(discard||!stagedOps.length){
    stagedCourses=null;originalCourses=null;stagedOps=[];
    localStorage.removeItem("staged_changes_"+activeSemesterId);
    $("#manage-panel").classList.add("hidden");$("#calendar-view").classList.remove("hidden");
    loadAll(activeSemesterId);
  }else{
    applyChanges();
  }
}

async function applyChanges(){
  if(!stagedOps.length){closeManagePanel(true);return;}
  // 正序执行所有操作
  var failed=false,errMsg="";
  for(var i=0;i<stagedOps.length;i++){
    var op=stagedOps[i];
    try{
      var res=await fetch(API+op.url,{method:op.method,headers:authHeaders(),body:op.body?JSON.stringify(op.body):undefined});
      if(!res.ok&&res.status!==204){failed=true;errMsg=(await res.json().catch(function(){return{detail:"HTTP "+res.status};})).detail||"未知错误";break;}
    }catch(e){failed=true;errMsg=e.message;break;}
  }
  if(failed){
    // 回滚
    for(var j=i-1;j>=0;j--){
      var rop=stagedOps[j];
      if(rop.reverseUrl){
        try{await fetch(API+rop.reverseUrl,{method:rop.reverseMethod,headers:authHeaders(),body:rop.reverseBody?JSON.stringify(rop.reverseBody):undefined});}catch(e){}
      }
    }
    // 保存用户修改到 localStorage 以便重试
    localStorage.setItem("staged_changes_"+activeSemesterId,JSON.stringify(stagedCourses));
    alert("保存失败："+errMsg+"\n\n您的修改已保存在本地，重新打开课程管理可以恢复。\n之前已应用的修改已全部回滚。");
    stagedOps=[]; // 清空操作队列，但保留 stagedCourses
    return;
  }
  // 成功
  stagedOps=[];originalCourses=null;stagedCourses=null;
  localStorage.removeItem("staged_changes_"+activeSemesterId);
  $("#manage-panel").classList.add("hidden");$("#calendar-view").classList.remove("hidden");
  await loadAll(activeSemesterId);
}

// ── 管理面板渲染 ────────────────────────────────
function renderManagePanel(){
  if(!stagedCourses||!stagedCourses.length){$("#manage-panel").innerHTML='<h2>📋 课程管理</h2><p class="loading">暂无课程</p><div class="modal-btns"><button class="btn" onclick="closeManagePanel(true)">✕ 放弃</button></div>';return;}
  var h='<h2>📋 课程管理</h2>';
  h+='<p class="hint">修改仅在点击「应用并返回」后生效。关闭或点「放弃」将丢弃所有修改。</p>';
  stagedCourses.forEach(function(c,i){
    h+='<div class="manage-course">';
    h+='<div class="manage-course-header" onclick="this.parentElement.querySelector(\'.manage-course-body\').classList.toggle(\'hidden\')">';
    h+='<span class="manage-course-name"><span style="display:inline-block;width:14px;height:14px;border-radius:3px;background:'+(c.color||"#6B7280")+';margin-right:6px;vertical-align:middle"></span>'+escHtml(c.name)+'</span>';
    h+='<span class="manage-course-meta">'+c.course_type+' · '+(c.teacher||"")+' · '+(c.sessions?c.sessions.length:0)+'时间块 · '+(c.tasks?c.tasks.length:0)+'任务</span></div>';
    h+='<div class="manage-course-body hidden">';
    // 编辑课程信息
    h+='<div class="manage-inline-edit" style="margin-bottom:8px">';
    h+='<input id="e-name-'+i+'" value="'+escHtml(c.name||"")+'" placeholder="课程名" style="width:140px" onchange="updateStagedCourse('+i+')">';
    h+='<input id="e-teacher-'+i+'" value="'+escHtml(c.teacher||"")+'" placeholder="教师" style="width:100px" onchange="updateStagedCourse('+i+')">';
    h+='<select id="e-type-'+i+'" onchange="updateStagedCourse('+i+')"><option value="必修课"'+(c.course_type==="必修课"?" selected":"")+'>必修课</option><option value="选修课"'+(c.course_type==="选修课"?" selected":"")+'>选修课</option><option value="体育课"'+(c.course_type==="体育课"?" selected":"")+'>体育课</option></select>';
    h+='<button class="btn btn-sm btn-danger" onclick="stageDeleteCourse('+i+')">删除课程</button></div>';
    // Sessions
    if(c.sessions&&c.sessions.length){h+='<div style="font-weight:600;font-size:13px;margin-top:6px">📅 上课时间</div>';
      c.sessions.forEach(function(s,si){var sid=s.id||('s'+si);h+='<div class="manage-session-row" id="sess-row-'+sid+'"><span class="sess-info" id="sess-info-'+sid+'">'+WEEKDAYS[s.day_of_week-1]+' 第'+s.period_start+'-'+s.period_end+'节 '+(s.classroom||"")+' '+s.weeks+'周</span><span class="sess-edit hidden" id="sess-edit-'+sid+'"><select id="se-day-'+sid+'">'+WEEKDAYS.map(function(d,j){return'<option value="'+(j+1)+'"'+(j+1===s.day_of_week?' selected':'')+'>'+d+'</option>';}).join("")+'</select><input id="se-ps-'+sid+'" value="'+s.period_start+'" style="width:32px" type="number" min="1" max="11">-<input id="se-pe-'+sid+'" value="'+s.period_end+'" style="width:32px" type="number" min="1" max="11"><input id="se-room-'+sid+'" value="'+escHtml(s.classroom||"")+'" placeholder="教室" style="width:56px"><input id="se-weeks-'+sid+'" value="'+s.weeks+'" style="width:50px"><button class="btn btn-sm" onclick="saveSessionEdit('+i+','+si+')">保存</button><button class="btn btn-sm" onclick="cancelSessionEdit('+i+','+si+')">取消</button></span><button class="btn btn-sm" onclick="toggleSessionEdit('+i+','+si+')">✏</button><button class="btn btn-sm btn-danger" onclick="stageDeleteSession('+i+','+si+')">✕</button></div>';});}
    // Tasks
    if(c.tasks&&c.tasks.length){h+='<div style="font-weight:600;font-size:13px;margin-top:6px">🔬 任务</div>';
      c.tasks.forEach(function(t,ti){var tid=t.id||('t'+ti);h+='<div class="manage-session-row" id="task-row-'+tid+'"><span class="sess-info" id="task-info-'+tid+'">'+escHtml(t.title)+' ('+(t.task_type||"任务")+') '+WEEKDAYS[(t.day_of_week||1)-1]+' 第'+(t.period_start||0)+'-'+(t.period_end||0)+'节 '+(t.classroom||"")+' 第'+(t.week_number||"")+'周</span><span class="sess-edit hidden" id="task-edit-'+tid+'"><input id="te-type-'+tid+'" value="'+escHtml(t.task_type||"")+'" style="width:60px" placeholder="类型"><select id="te-day-'+tid+'">'+WEEKDAYS.map(function(d,j){return'<option value="'+(j+1)+'"'+(j+1===(t.day_of_week||1)?' selected':'')+'>'+d+'</option>';}).join("")+'</select><input id="te-ps-'+tid+'" value="'+(t.period_start||1)+'" style="width:32px" type="number" min="1" max="11">-<input id="te-pe-'+tid+'" value="'+(t.period_end||1)+'" style="width:32px" type="number" min="1" max="11"><input id="te-room-'+tid+'" value="'+escHtml(t.classroom||"")+'" placeholder="教室" style="width:56px"><input id="te-week-'+tid+'" value="'+(t.week_number||1)+'" style="width:36px" type="number" min="1" max="52"><button class="btn btn-sm" onclick="saveTaskEdit('+i+','+ti+')">保存</button><button class="btn btn-sm" onclick="cancelTaskEdit('+i+','+ti+')">取消</button></span><button class="btn btn-sm" onclick="toggleTaskEdit('+i+','+ti+')">✏</button><button class="btn btn-sm btn-danger" onclick="stageDeleteTask('+i+','+ti+')">✕</button></div>';});}
    // 添加 session
    h+='<div class="manage-inline-edit" style="margin-top:6px">＋时间块: <select id="ns-day-'+i+'">'+WEEKDAYS.map(function(d,j){return'<option value="'+(j+1)+'">'+d+'</option>';}).join("")+'</select>';
    h+='<input id="ns-ps-'+i+'" value="1" style="width:36px" type="number" min="1" max="11">-<input id="ns-pe-'+i+'" value="2" style="width:36px" type="number" min="1" max="11">节';
    h+='<input id="ns-room-'+i+'" placeholder="教室" style="width:64px"><input id="ns-weeks-'+i+'" value="1-18" style="width:54px">';
    h+='<button class="btn btn-sm" onclick="stageAddSession('+i+')">＋时间块</button></div>';
    // 添加 task
    h+='<div class="manage-inline-edit" style="margin-top:4px;flex-wrap:wrap;gap:2px">＋任务: ';
    h+='<input id="nt-type-'+i+'" placeholder="类型" style="width:60px">';
    // 日期输入区（默认显示日期，可切换为周次模式）
    h+='<span id="nt-date-group-'+i+'"><input id="nt-date-'+i+'" type="date" style="width:110px;font-size:12px" onchange="onTaskDateChange('+i+')">';
    h+='<button class="btn btn-sm" style="font-size:10px;padding:2px 4px" onclick="toggleDateMode('+i+');return false" title="切换为周次输入">⇄</button></span>';
    h+='<span id="nt-week-group-'+i+'" class="hidden"><input id="nt-week-'+i+'" value="'+viewWeek+'" style="width:30px" type="number" min="1" max="52" onchange="updateTaskDate('+i+')">周';
    h+='<select id="nt-day-'+i+'" onchange="updateTaskDate('+i+')">'+WEEKDAYS.map(function(d,j){return'<option value="'+(j+1)+'">'+d+'</option>';}).join("")+'</select>';
    h+='<button class="btn btn-sm" style="font-size:10px;padding:2px 4px" onclick="toggleDateMode('+i+');return false" title="切换为日期输入">⇄</button></span>';
    // 时间输入区（默认显示时钟，可切换为课时模式）
    h+='<span id="nt-time-group-'+i+'"><input id="nt-stime-'+i+'" placeholder="开始" style="width:46px;font-size:11px" title="HH:MM">';
    h+='<input id="nt-etime-'+i+'" placeholder="结束" style="width:46px;font-size:11px" title="HH:MM">';
    h+='<button class="btn btn-sm" style="font-size:10px;padding:2px 4px" onclick="toggleTimeMode('+i+');return false" title="切换为课时输入">⇄</button></span>';
    h+='<span id="nt-period-group-'+i+'" class="hidden"><input id="nt-ps-'+i+'" value="1" style="width:28px" type="number" min="1" max="12">-<input id="nt-pe-'+i+'" value="2" style="width:28px" type="number" min="1" max="12">节';
    h+='<button class="btn btn-sm" style="font-size:10px;padding:2px 4px" onclick="toggleTimeMode('+i+');return false" title="切换为时间输入">⇄</button></span>';
    h+='<input id="nt-room-'+i+'" placeholder="教室" style="width:52px">';
    h+='<span id="nt-date-label-'+i+'" style="font-size:9px;color:#6B7280"></span>';
    h+='<button class="btn btn-sm" onclick="stageAddTask('+i+')">＋</button></div>';
    h+='</div></div>';
  });
  h+='<div class="modal-btns" style="position:sticky;bottom:0;background:#fff;padding:12px 0;border-top:2px solid #E5E7EB;margin-top:12px">';
  h+='<button class="btn btn-primary" onclick="closeManagePanel(false)">✅ 应用并返回</button>';
  h+='<button class="btn" onclick="closeManagePanel(true)">✕ 放弃修改</button></div>';
  $("#manage-panel").innerHTML=h;
}

// ── 暂存操作（修改本地副本，记录反向操作）───────
function updateStagedCourse(i){
  if(!stagedCourses)return;
  stagedCourses[i].name=$("#e-name-"+i).value.trim();
  stagedCourses[i].teacher=$("#e-teacher-"+i).value.trim()||null;
  stagedCourses[i].course_type=$("#e-type-"+i).value;
  // 记录操作: PATCH /courses/{id}
  var c=stagedCourses[i];
  stagedOps.push({method:"PATCH",url:"/courses/"+c.id,body:{name:c.name,teacher:c.teacher,course_type:c.course_type}});
  renderManagePanel();
}

function stageDeleteCourse(i){
  var c=stagedCourses[i];if(!c)return;
  showConfirm("删除课程","确定删除「"+c.name+"」？",function(){
    stagedOps.push({method:"DELETE",url:"/courses/"+c.id,body:null});
    stagedCourses.splice(i,1);
    renderManagePanel();
  });
}

function stageAddSession(i){
  var c=stagedCourses[i];if(!c)return;
  var day=parseInt($("#ns-day-"+i).value),ps=parseInt($("#ns-ps-"+i).value),pe=parseInt($("#ns-pe-"+i).value);
  var room=$("#ns-room-"+i).value.trim()||null,weeks=$("#ns-weeks-"+i).value.trim()||"1-18";
  if(ps>pe){alert("开始节次不能大于结束节次");return;}
  var newSess={id:-(Date.now()),course_id:c.id,day_of_week:day,period_start:ps,period_end:pe,classroom:room,weeks:weeks};
  if(!c.sessions)c.sessions=[];
  c.sessions.push(newSess);
  stagedOps.push({method:"POST",url:"/courses/"+c.id+"/sessions",body:{day_of_week:day,period_start:ps,period_end:pe,classroom:room,weeks:weeks},
    reverseUrl:"/courses/"+c.id+"/sessions/${tempId}",reverseMethod:"DELETE"});
  renderManagePanel();
}

function stageDeleteSession(i,si){
  var c=stagedCourses[i],s=c.sessions[si];
  if(s.id>0){stagedOps.push({method:"DELETE",url:"/courses/"+c.id+"/sessions/"+s.id,body:null,reverseUrl:"/courses/"+c.id+"/sessions",reverseMethod:"POST",reverseBody:{day_of_week:s.day_of_week,period_start:s.period_start,period_end:s.period_end,classroom:s.classroom,weeks:s.weeks}});}
  c.sessions.splice(si,1);renderManagePanel();
}

function stageAddTask(i){
  var c=stagedCourses[i];if(!c)return;
  var type=$("#nt-type-"+i).value.trim();
  var day=parseInt($("#nt-day-"+i).value),ps=parseInt($("#nt-ps-"+i).value),pe=parseInt($("#nt-pe-"+i).value);
  var room=$("#nt-room-"+i).value.trim()||null,week=parseInt($("#nt-week-"+i).value);
  var sdate=$("#nt-date-"+i).value||null;
  var stime=$("#nt-stime-"+i).value.trim()||null,etime=$("#nt-etime-"+i).value.trim()||null;
  if(!type){alert("请填写任务类型");return;}
  if(ps>pe){alert("开始节次不能大于结束节次");return;}
  var autoTitle="["+type+"] "+c.name;
  var newTask={id:-(Date.now()),title:autoTitle,task_type:type,day_of_week:day,period_start:ps,period_end:pe,classroom:room,week_number:week,scheduled_date:sdate,start_time:stime,end_time:etime,course_id:c.id};
  if(!c.tasks)c.tasks=[];
  c.tasks.push(newTask);
  stagedOps.push({method:"POST",url:"/courses/"+c.id+"/tasks",body:{task_type:type,day_of_week:day,period_start:ps,period_end:pe,classroom:room,week_number:week,scheduled_date:sdate,start_time:stime,end_time:etime},
    reverseUrl:"/tasks/${tempId}",reverseMethod:"DELETE"});
  renderManagePanel();
}
function onTaskDateChange(i){
  var sdate=$("#nt-date-"+i).value;
  if(!sdate||!semesterStartDate)return;
  var d=new Date(sdate),ref=new Date(semesterStartDate);
  var delta=Math.floor((d-ref)/86400000);
  var wk=Math.max(1,Math.floor(delta/7)+1);
  var dow=d.getDay();dow=dow===0?7:dow; // Sun=7
  $("#nt-week-"+i).value=wk;$("#nt-day-"+i).value=dow;
  updateTaskDate(i);
}

function stageDeleteTask(i,ti){
  var c=stagedCourses[i],t=c.tasks[ti];
  if(t.id>0){stagedOps.push({method:"DELETE",url:"/tasks/"+t.id,body:null,reverseUrl:"/courses/"+c.id+"/tasks",reverseMethod:"POST",reverseBody:{task_type:t.task_type,day_of_week:t.day_of_week,period_start:t.period_start,period_end:t.period_end,classroom:t.classroom,week_number:t.week_number,scheduled_date:t.scheduled_date||null,start_time:t.start_time||null,end_time:t.end_time||null}});}
  c.tasks.splice(ti,1);renderManagePanel();
}

// ── 工具 ────────────────────────────────────────
function escHtml(s){return(String(s||"")).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");}

// ── Session/Task 内联编辑 ──────────────────────
function toggleSessionEdit(ci,si){
  var c=stagedCourses[ci],s=c.sessions[si],sid=s.id||('s'+si);
  var info=$("#sess-info-"+sid),edit=$("#sess-edit-"+sid);
  if(!info||!edit)return;
  if(!edit.classList.contains("hidden")){cancelSessionEdit(ci,si);return;}
  info.classList.add("hidden");edit.classList.remove("hidden");
}
function cancelSessionEdit(ci,si){
  var s=stagedCourses[ci].sessions[si],sid=s.id||('s'+si);
  var info=$("#sess-info-"+sid),edit=$("#sess-edit-"+sid);
  if(info)info.classList.remove("hidden");if(edit)edit.classList.add("hidden");
}
function saveSessionEdit(ci,si){
  var c=stagedCourses[ci],s=c.sessions[si],sid=s.id||('s'+si);
  s.day_of_week=parseInt($("#se-day-"+sid).value);
  s.period_start=parseInt($("#se-ps-"+sid).value);s.period_end=parseInt($("#se-pe-"+sid).value);
  s.classroom=$("#se-room-"+sid).value.trim()||null;s.weeks=$("#se-weeks-"+sid).value.trim()||"1-18";
  if(s.period_start>s.period_end){alert("开始节次不能大于结束节次");return;}
  if(s.id>0)stagedOps.push({method:"PATCH",url:"/courses/"+c.id+"/sessions/"+s.id,body:{day_of_week:s.day_of_week,period_start:s.period_start,period_end:s.period_end,classroom:s.classroom,weeks:s.weeks}});
  renderManagePanel();
}

function toggleTaskEdit(ci,ti){
  var t=stagedCourses[ci].tasks[ti],tid=t.id||('t'+ti);
  var info=$("#task-info-"+tid),edit=$("#task-edit-"+tid);
  if(!info||!edit)return;
  if(!edit.classList.contains("hidden")){cancelTaskEdit(ci,ti);return;}
  info.classList.add("hidden");edit.classList.remove("hidden");
}
function cancelTaskEdit(ci,ti){
  var t=stagedCourses[ci].tasks[ti],tid=t.id||('t'+ti);
  var info=$("#task-info-"+tid),edit=$("#task-edit-"+tid);
  if(info)info.classList.remove("hidden");if(edit)edit.classList.add("hidden");
}
function saveTaskEdit(ci,ti){
  var c=stagedCourses[ci],t=c.tasks[ti],tid=t.id||('t'+ti);
  t.task_type=$("#te-type-"+tid).value.trim();t.day_of_week=parseInt($("#te-day-"+tid).value);
  t.period_start=parseInt($("#te-ps-"+tid).value);t.period_end=parseInt($("#te-pe-"+tid).value);
  t.classroom=$("#te-room-"+tid).value.trim()||null;t.week_number=parseInt($("#te-week-"+tid).value);
  if(!t.task_type){alert("请填写任务类型");return;}if(t.period_start>t.period_end){alert("开始节次不能大于结束节次");return;}
  t.title="["+t.task_type+"] "+c.name;
  if(t.id>0)stagedOps.push({method:"PATCH",url:"/tasks/"+t.id,body:{task_type:t.task_type,day_of_week:t.day_of_week,period_start:t.period_start,period_end:t.period_end,classroom:t.classroom,week_number:t.week_number}});
  renderManagePanel();
}

// ── 日期计算 ────────────────────────────────────
function updateTaskDate(i){
  var w=parseInt($("#nt-week-"+i).value)||viewWeek;
  var day=parseInt($("#nt-day-"+i).value)||1;
  var dateEl=$("#nt-date-label-"+i);
  if(!semesterStartDate||!dateEl)return;
  var mon=new Date(semesterStartDate);mon.setDate(mon.getDate()+(w-1)*7);
  var startDow=(mon.getDay()+6)%7;
  mon.setDate(mon.getDate()-startDow);
  var d=new Date(mon);d.setDate(mon.getDate()+day-1);
  dateEl.textContent='📅 '+(d.getMonth()+1)+'/'+d.getDate();
}

// ── 日期/时间模式切换 ──────────────────────────
function toggleDateMode(i){
  var dg=$("#nt-date-group-"+i),wg=$("#nt-week-group-"+i);
  if(dg.classList.contains("hidden")){dg.classList.remove("hidden");wg.classList.add("hidden");}
  else{dg.classList.add("hidden");wg.classList.remove("hidden");updateTaskDate(i);}
}
function toggleTimeMode(i){
  var tg=$("#nt-time-group-"+i),pg=$("#nt-period-group-"+i);
  if(tg.classList.contains("hidden")){tg.classList.remove("hidden");pg.classList.add("hidden");}
  else{tg.classList.add("hidden");pg.classList.remove("hidden");}
}

// ── 滑动切换周 ──────────────────────────────────
var touchStartX=0,touchStartY=0;
document.addEventListener("DOMContentLoaded",function(){
  var cal=document.getElementById("calendar-grid");
  if(!cal)return;
  cal.addEventListener("touchstart",function(e){touchStartX=e.touches[0].clientX;touchStartY=e.touches[0].clientY;},{passive:true});
  cal.addEventListener("touchend",function(e){
    var dx=e.changedTouches[0].clientX-touchStartX;
    var dy=e.changedTouches[0].clientY-touchStartY;
    if(Math.abs(dx)>Math.abs(dy)&&Math.abs(dx)>50){
      if(dx>0){changeWeek(viewWeek-1);}else{changeWeek(viewWeek+1);}
    }
  });
});

// ── 窗口大小变化时重新渲染 ──────────────────────
var resizeTimer=null;
window.addEventListener("resize",function(){clearTimeout(resizeTimer);resizeTimer=setTimeout(function(){if(events.length)renderGrid();},200);});

// ── 启动 ────────────────────────────────────────
init();
