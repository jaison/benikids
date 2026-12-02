function pageSize(){ return cfg.layoutMode === 'klein' ? 9 : 4; }
function visibleTiles(){ return cfg.tiles.filter(t => t.visible); }
function isMediaLibraryTile(tile){
  return !!tile&&Array.isArray(tile.cmd)&&tile.cmd.length===1&&tile.cmd[0]==='special:filme-musik';
}
// Tiles da tela da criança: visíveis e, depois da escolha Aprender/Jogar, só os da categoria (escolha.js).
function kidsTiles(){ return visibleTiles().filter(t=>typeof escolhaTileNaLista!=='function'||escolhaTileNaLista(t)); }
function pageCount(){ return Math.max(1, Math.ceil(kidsTiles().length / pageSize())); }
function tilesForPage(page){ const all=kidsTiles(); const size=pageSize(); return all.slice(page*size, page*size + size); }
async function loadConfig(carimbo){
  // Cada pedido leva um número. Se outro GET sair depois, esta resposta não
  // pisa nos tiles nem grava o carimbo. O carimbo só entra no sucesso do mais novo.
  const pedido=typeof reservarPedidoConfig==='function'?reservarPedidoConfig(carimbo):0;
  const liberar=typeof segurarConfigMaisNovo==='function'?segurarConfigMaisNovo():function(){};
  const velho=function(){ return pedido!==0&&typeof pedidoConfigVelho==='function'&&pedidoConfigVelho(pedido); };
  // Resposta antiga espera a mais nova. Se essa também falhar e não houver tiles, o erro sobe.
  const ceder=async function(){
    if(typeof esperarConfigMaisNovo==='function') await esperarConfigMaisNovo();
    if(cfg&&Array.isArray(cfg.tiles)) return;
    throw new Error('Config could not be loaded');
  };
  try{
    const response=await fetch('/api/config',{cache:'no-store'});
    if(velho()){ await ceder(); return; }
    if(!response.ok) throw new Error('Config could not be loaded');
    const data=await response.json();
    if(velho()){ await ceder(); return; }
    if(!data||typeof data!=='object'||!Array.isArray(data.tiles)) throw new Error('Invalid config response');
    // A página em que a criança está só vive na memória. Um reload por carimbo
    // (tiles novos do itch, por exemplo) não pode devolvê-la à primeira página.
    const mesmaCrianca=!!cfg&&data.activeProfileId===cfg.activeProfileId;
    const paginaVista=mesmaCrianca&&typeof cfg.currentPage==='number'?cfg.currentPage:null;
    cfg=data;
    if(carimbo!=null&&String(carimbo)!==''&&paginaVista!==null) cfg.currentPage=paginaVista;
    else if(typeof cfg.currentPage!=='number') cfg.currentPage=0;
    // Um erro ao desenhar (ex.: um script da página que não carregou) não apaga a
    // configuração válida: quem chamou fica sabendo pela etapa 'render'.
    try{
      await loadInterfaceLanguage(cfg.language);
      if(typeof escolhaAplicarPaginaRetorno==='function') escolhaAplicarPaginaRetorno();
      renderAll();
    }catch(e){
      const erro=e instanceof Error?e:new Error(String(e));
      erro.etapa='render';
      if(typeof responderPedidoConfig==='function') responderPedidoConfig(pedido, true);
      throw erro;
    }
    if(velho()){ await ceder(); return; }
    if(typeof responderPedidoConfig==='function') responderPedidoConfig(pedido, true);
  }catch(e){
    if(!(e&&e.etapa==='render')&&typeof responderPedidoConfig==='function') responderPedidoConfig(pedido, false);
    if(velho()&&cfg&&Array.isArray(cfg.tiles)){
      if(typeof esperarConfigMaisNovo==='function') await esperarConfigMaisNovo();
      return;
    }
    throw e;
  }finally{
    liberar();
  }
}
async function loadApps(refreshAdmin=false){
  appCatalogState='loading';
  if(cfg&&typeof renderCatalogStates==='function') renderCatalogStates();
  try{
    const response=await fetch('/api/apps',{cache:'no-store'});
    if(!response.ok) throw new Error('App catalog could not be loaded');
    const data=await response.json();
    if(!Array.isArray(data)) throw new Error('Invalid app catalog response');
    appOptions=data;
    appCatalogState=appOptions.length?'ready':'empty';
  }catch(e){
    appOptions=[];
    appCatalogState='error';
  }
  if(cfg&&refreshAdmin) renderAdmin();
}
async function loadRecommendations(){
  recommendationState='loading';
  if(cfg&&typeof renderRecommendations==='function') renderRecommendations();
  try{
    const response=await fetch('/api/recommendations',{cache:'no-store'});
    if(!response.ok) throw new Error('Recommendations could not be loaded');
    const data=await response.json();
    if(!Array.isArray(data)) throw new Error('Invalid recommendations response');
    recommendations=data;
    recommendationState=recommendations.length?'ready':'empty';
  }catch(e){
    recommendations=[];
    recommendationState='error';
  }
  if(cfg&&typeof renderRecommendations==='function') renderRecommendations();
}
async function loadFeatures(){
  try{
    const response=await fetch('/api/features',{cache:'no-store'});
    if(!response.ok) return;
    const data=await response.json();
    if(data&&typeof data==='object'){
      features=data;
      const shutdownBtn=document.getElementById('shutdownBtn');
      if(shutdownBtn) shutdownBtn.style.display=features.shutdownAvailable?'':'none';
      const catalogRow=document.getElementById('catalogInstallRow');
      if(catalogRow) catalogRow.hidden=!features.catalogInstallAvailable;
      const dnsRow=document.getElementById('dnsFamiliaRow');
      if(dnsRow) dnsRow.hidden=!features.dnsFamiliaAvailable;
      if(features.dnsFamiliaAvailable) carregarFiltroInternet();
      announceFocusedTile();
    }
  }catch(e){}
}
async function loadBrowsers(refreshAdmin=false){
  browserCatalogState='loading';
  if(cfg&&typeof renderCatalogStates==='function') renderCatalogStates();
  try{
    const response=await fetch('/api/browsers',{cache:'no-store'});
    if(!response.ok) throw new Error('Browser catalog could not be loaded');
    const data=await response.json();
    if(!Array.isArray(data)) throw new Error('Invalid browser catalog response');
    browserOptions=data;
    browserCatalogState=browserOptions.some(browser=>browser.installed)?'ready':'empty';
  }catch(e){
    browserOptions=[];
    browserCatalogState='error';
  }
  if(cfg&&refreshAdmin) renderAdmin();
}
function showLauncherStartupState(state){
  const grid=document.getElementById('grid');
  const title=document.getElementById('title');
  document.getElementById('kids').classList.remove('hidden');
  document.getElementById('admin').classList.add('hidden');
  document.querySelector('.cornerbar').classList.add('hidden');
  document.getElementById('navLeft').classList.add('hidden');
  document.getElementById('navRight').classList.add('hidden');
  title.textContent=state==='error'?uiText.startupErrorTitle:'';
  grid.className='grid gross';
  grid.replaceChildren();
  const status=document.createElement('section');
  status.id='startupState';
  status.setAttribute('aria-live','polite');
  renderUiState(
    status,
    state,
    state==='error'?uiText.startupError:uiText.startupLoading,
    state==='error'?bootstrapLauncher:null
  );
  status.classList.add('launcher-state');
  grid.appendChild(status);
}
// Navegador sem -webkit-text-security (Firefox antigo): o PIN volta a ser password
// para nunca aparecer às claras.
if(!(window.CSS&&CSS.supports&&CSS.supports('-webkit-text-security','disc'))){document.querySelectorAll('input.campo-pin').forEach(function(c){c.type='password';});}
// Último erro do carregamento (o menu nativo manda para o diagnóstico).
let launcherLoadError=null;
async function bootstrapLauncher(){
  if(bootstrapPromise) return bootstrapPromise;
  showLauncherStartupState('loading');
  launcherLoadError=null;
  bootstrapPromise=(async()=>{
    try{
      await loadConfig();
    }catch(e){
      launcherLoadError=e;
      // só a falha ao buscar a configuração desiste; erro de desenho segue com o cfg
      if(!cfg||!e||e.etapa!=='render'){
        cfg=null;
        showLauncherStartupState('error');
        return false;
      }
    }
    await Promise.all([
      loadApps(),
      loadRecommendations(),
      loadFeatures(),
      loadBrowsers()
    ]);
    try{ await autoScanRecommendations(); }catch(e){}
    await pollTimer();
    if(timerPollInterval===null) timerPollInterval=setInterval(pollTimer,10000);
    await pollAvailability();
    if(availabilityPollInterval===null) availabilityPollInterval=setInterval(pollAvailability,10000);
    await startupUpdateCheck();
    playStoredLauncherReturn(cfg.activeProfileId||'default');
    return true;
  })();
  try{
    return await bootstrapPromise;
  }finally{
    bootstrapPromise=null;
  }
}
function applyDynamicTheme(){
  const body=document.body;
  const bg=document.getElementById('themeBg');
  if(!cfg || cfg.theme!=='custom'){
    if(bg) bg.style.backgroundImage='';
    return;
  }
  const c=cfg.customColors||{};
  if(c.bg1) body.style.setProperty('--bg1',c.bg1);
  if(c.bg2) body.style.setProperty('--bg2',c.bg2);
  if(c.text) body.style.setProperty('--text',c.text);
  if(c.btn) body.style.setProperty('--btn',c.btn);
  if(c.card) body.style.setProperty('--card',c.card);
  if(c.btnText) body.style.setProperty('--btn-text',c.btnText);
  if(c.smallbtnBg) body.style.setProperty('--smallbtn-bg',c.smallbtnBg);
  if(c.inputBorder) body.style.setProperty('--input-border',c.inputBorder);
  if(c.recShadow) body.style.setProperty('--rec-shadow',c.recShadow);
  if(c.shadow) body.style.setProperty('--shadow',c.shadow);
  if(bg){
    if(cfg.customBackground){
      bg.style.backgroundImage='url('+cfg.customBackground+')';
      bg.style.opacity='1';
    }else{
      bg.style.backgroundImage='';
      bg.style.opacity='0';
    }
  }
}
function renderAll(){
  renderLocalizedChrome();
  applyThemeRuntime(document.body,cfg);
  applyAccessibilityRuntime(document.body,cfg);
  scheduleThemeRuntimeRefresh(document.body,()=>cfg);
  applyDynamicTheme();
  document.getElementById('title').textContent=cfg.title||'Hello Kiddo 🌈';
  const isAdmin=!document.getElementById('admin').classList.contains('hidden');
  const cornerbar=document.querySelector('.cornerbar');
  cornerbar.classList.toggle('hidden',isAdmin);
  const parentBtn=document.getElementById('parentBtn');
  setIconLabel(parentBtn,isAdmin?'back':'system',isAdmin?(uiText.back||'Back'):(cfg.parentLabel||'Parent'));
  parentBtn.style.position='relative';
  let badge=parentBtn.querySelector('.update-badge');
  if(updateAvailable && !isAdmin){
    if(!badge){
      badge=document.createElement('span');
      badge.className='update-badge';
      parentBtn.appendChild(badge);
    }
    badge.textContent='1';
  }else if(badge){
    badge.remove();
  }
  setIconLabel(document.getElementById('exitBtn'),'exit',cfg.exitLabel||'Exit kids mode');
  const shutdownBtn=document.getElementById('shutdownBtn');
  setIconLabel(shutdownBtn,'power',cfg.shutdownLabel||'Shut down');
  shutdownBtn.style.display=features.shutdownAvailable?'':'none';
  renderProfileButton();
  const grid=document.getElementById('grid');
  // Um redesenho no meio do gesto não pode apagar a animação da página.
  const entrando=grid.classList.contains('page-enter-next');
  const voltando=grid.classList.contains('page-enter-back');
  grid.className='grid '+(cfg.layoutMode||'gross');
  if(entrando) grid.classList.add('page-enter-next');
  if(voltando) grid.classList.add('page-enter-back');
  const pc=pageCount();
  if(cfg.currentPage>=pc) cfg.currentPage=pc-1;
  if(cfg.currentPage<0) cfg.currentPage=0;
  renderKids();
  renderAdmin();
  renderNav();
  maybeOpenFirstRun();
  if(!availabilityStatus.profileAllowed&&document.getElementById('admin').classList.contains('hidden')){
    showAvailabilityBlock('profile_schedule');
  }
}
function renderKids(){
  const grid=document.getElementById('grid');
  grid.innerHTML='';
  if(typeof renderEscolha==='function'&&renderEscolha(grid)) return;
  const tiles=tilesForPage(cfg.currentPage);
  const size=pageSize();
  let lastLaunched='';
  const blocked=blockedTileIds();
  try{ lastLaunched=localStorage.getItem(profileStorageKey())||''; }catch(e){}
  if(tiles.length===0){
    const empty=document.createElement('div');
    empty.className='empty-state';
    const emptyEmoji=document.createElement('div');
    emptyEmoji.className='emoji';
    emptyEmoji.textContent=uiText.emptyStateEmoji||'🤔';
    const emptyText=document.createElement('p');
    emptyText.textContent=uiText.emptyStateText||'Frag Mama oder Papa, um Apps hinzuzufügen!';
    empty.append(emptyEmoji,emptyText);
    grid.appendChild(empty);
    return;
  }
  for(let i=0;i<size;i++){
    if(i<tiles.length){
      const tile=tiles[i];
      const btn=document.createElement('button');
      btn.className='tile'+(tile.id===lastLaunched?' last-launched':'');
      btn.dataset.tileId=tile.id;
      if(blocked.has(tile.id)){
        btn.classList.add('unavailable');
        btn.setAttribute('aria-disabled','true');
      }
      btn.style.position='relative';
      btn.onclick=event=>{
        if(tileClickSuppressed(event)) return;
        if(blocked.has(tile.id)){
          playFeedbackSound('blocked');
          showAvailabilityBlock(
            (typeof usageLimitReason==='function'&&usageLimitReason(tile.id))||
            (availabilityStatus.profileAllowed?'app_schedule':'profile_schedule'),
            tile.id
          );
        }else{
          launchTile(tile.id);
        }
      };
      btn.onfocus=()=>{ focusedTileIndex=i; updateTileFocus(false); scheduleTileSpeech(tile.id); };
      const tileEmoji=createTileVisual(tile.emoji,'emoji');
      const tileLabel=document.createElement('div');
      tileLabel.textContent=tile.label||'';
      btn.append(tileEmoji,tileLabel);
      if(tile.gamepad===true){
        // selo 🎮: dá para jogar só com o controle (Pais → Sistema → Controles)
        const pad=document.createElement('span');
        pad.className='tile-gamepad';
        pad.textContent='🎮';
        pad.title='Funciona com o controle';
        pad.setAttribute('aria-hidden','true');
        btn.appendChild(pad);
        btn.setAttribute('aria-label',(tile.label||'')+' — funciona com o controle');
      }
      if(tile.id===lastLaunched){
        const star=createLocalIcon('star','last-star');
        btn.appendChild(star);
      }
      grid.appendChild(btn);
    } else {
      const ph=document.createElement('div');
      ph.className='tile placeholder';
      const phEmoji=createTileVisual('✨','emoji');
      ph.append(phEmoji,document.createElement('div'));
      grid.appendChild(ph);
    }
  }
  if(focusedTileIndex>=tiles.length) focusedTileIndex=0;
  updateTileFocus();
}
function renderNav(){ const homeHidden=document.getElementById('kids').classList.contains('hidden')||(typeof escolhaNaTela==='function'&&escolhaNaTela()); document.getElementById('navLeft').classList.toggle('hidden', homeHidden||cfg.currentPage<=0); document.getElementById('navRight').classList.toggle('hidden', homeHidden||cfg.currentPage>=pageCount()-1); }
function changePage(dir){
  if(typeof escolhaNaTela==='function'&&escolhaNaTela()) return;
  const nextPage=Math.max(0,Math.min(pageCount()-1,cfg.currentPage+dir));
  if(nextPage===cfg.currentPage) return;
  cfg.currentPage=nextPage;
  focusedTileIndex=0;
  renderAll();
  playLauncherPageTransition(dir);
  playFeedbackSound('navigate');
}
// INICIO aviso app faltando
function avisoAppNaoInstalado(label){
  const nome=String(label||'').trim();
  const titulo=nome&&nome.indexOf('img:')<0?nome+' — Ainda não instalado':'Ainda não instalado';
  return {titulo:'📦 '+titulo, corpo:'Peça para a mamãe ou o papai instalar este app.'};
}
// FIM aviso app faltando
let startFeedbackTimer=null;
function hideStartFeedback(){
  if(startFeedbackTimer!==null) clearTimeout(startFeedbackTimer);
  startFeedbackTimer=null;
  const overlay=document.getElementById('startOverlay');
  overlay.classList.add('hidden');
  overlay.classList.remove('launch-starting','launch-success');
}
function showStartFeedback(tile){
  const overlay=document.getElementById('startOverlay');
  const emoji=document.getElementById('startEmoji');
  const text=document.getElementById('startText');
  renderTileVisual(emoji,tile.emoji,'start-tile-visual');
  text.textContent=(uiText.startingApp||'Starte {app}...').replace('{app}',tile.label||'');
  overlay.classList.remove('hidden');
  setLaunchMotionState(overlay,'starting');
  if(startFeedbackTimer!==null) clearTimeout(startFeedbackTimer);
  startFeedbackTimer=setTimeout(hideStartFeedback,1500);
}
function showLaunchSuccess(tile){
  const overlay=document.getElementById('startOverlay');
  renderTileVisual(document.getElementById('startEmoji'),'✨','start-tile-visual');
  document.getElementById('startText').textContent=(uiText.startedApp||'{app} is ready').replace('{app}',tile.label||'');
  setLaunchMotionState(overlay,'success');
  playFeedbackSound('success');
  playCelebrationMoment(cfg);
  if(startFeedbackTimer!==null) clearTimeout(startFeedbackTimer);
  startFeedbackTimer=setTimeout(hideStartFeedback,900);
}
function showLaunchWarning(tile,status){
  // O nome passa pelo mesmo aviso do "não instalado": capa ("img:") não vira título.
  const rotulo=avisoAppNaoInstalado(tile&&tile.label).titulo;
  const corte=rotulo.indexOf(' — ');
  const nome=corte>=0?rotulo.slice(2,corte):'Este app';
  const overlay=document.getElementById('startOverlay');
  const emoji=document.getElementById('startEmoji');
  const text=document.getElementById('startText');
  let frase='Não deu para abrir '+nome+'. Tente de novo daqui a pouco.';
  let icone='😕';
  if(status==='crashed'){
    frase='Não deu para abrir '+nome+'. Este app fechou sozinho. Peça ajuda para a mamãe ou o papai.';
  }
  if(emoji) emoji.textContent=icone;
  if(text) text.textContent=frase;
  if(overlay) overlay.classList.remove('hidden','launch-starting','launch-success');
  if(startFeedbackTimer!==null) clearTimeout(startFeedbackTimer);
  startFeedbackTimer=setTimeout(hideStartFeedback,8000);
}
async function launchTile(id){
  const tile=cfg.tiles.find(t=>t.id===id);
  if(!tile) return;
  cancelTileSpeech();
  playFeedbackSound('launch');
  if(isMediaLibraryTile(tile)){
    try{ localStorage.setItem(profileStorageKey(),id); }catch(e){}
    rememberLauncherPageReturn(cfg.activeProfileId||'default',id);
    if(typeof escolhaLembrarRetorno==='function') escolhaLembrarRetorno();
    window.location='/media.html?tile='+encodeURIComponent(id);
    return;
  }
  showStartFeedback(tile);
  armLauncherFocusReturn(id);
  try{
    const response=await fetch('/launch/'+encodeURIComponent(id), {method:'POST'});
    if(response.status===403){
      cancelLauncherFocusReturn();
      hideStartFeedback();
      const data=await response.json();
      showAvailabilityBlock(data.reason||'profile_schedule',id);
      await pollAvailability();
      return;
    }
    if(response.status===404){
      cancelLauncherFocusReturn();
      hideStartFeedback();
      let data={};
      try{ data=await response.json(); }catch(e){}
      // "gone": o jogo saiu do menu. Recarrega os tiles, sem aviso.
      // "missing": ainda não instalado. Um aviso só, com o nome e sem a capa.
      if(data.status==='missing'){
        const aviso=avisoAppNaoInstalado(tile.label);
        if(typeof showUsageMessage==='function') showUsageMessage(aviso.titulo, aviso.corpo);
        return;
      }
      if(typeof loadConfig==='function'){
        try{ await loadConfig(); }catch(e){}
      }
      return;
    }
    if(!response.ok&&!response.redirected){
      cancelLauncherFocusReturn();
      let status='';
      try{ status=(await response.json()).status||''; }catch(e){}
      showLaunchWarning(tile,status);
      return;
    }
    try{ localStorage.setItem(profileStorageKey(),id); }catch(e){}
    if(response.redirected){
      cancelLauncherFocusReturn();
      rememberLauncherPageReturn(cfg.activeProfileId||'default',id);
    if(typeof escolhaLembrarRetorno==='function') escolhaLembrarRetorno();
      window.location=response.url;
      return;
    }
    showLaunchSuccess(tile);
  }catch(e){ cancelLauncherFocusReturn(); }
}

// PIN handling
function handleParentClick(){ if(document.getElementById('admin').classList.contains('hidden')){ openAdmin(); } else { closeAdmin(); } }
function requestPin(callback){ pinCallback=callback; showPin(); }
function openAdmin(){ if(cfg.pinConfigured){ requestPin(enterAdmin); return; } enterAdmin(); }
function showPin(){ pinReturnFocus=document.activeElement; document.getElementById('pin').classList.remove('hidden'); document.getElementById('pinInput').value=''; document.getElementById('pinErr').textContent=''; document.getElementById('pinInput').focus(); }
function hidePin(){ document.getElementById('pin').classList.add('hidden'); }
function cancelPin(){ hidePin(); document.getElementById('pinInput').value=''; document.getElementById('pinErr').textContent=''; pinCallback=null; if(pinReturnFocus&&pinReturnFocus.isConnected) pinReturnFocus.focus(); pinReturnFocus=null; }
async function submitPin(){ const val=document.getElementById('pinInput').value; const r=await fetch('/api/verify-pin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:val})}); const data=await r.json(); if(data.valid){ hidePin(); pinReturnFocus=null; if(pinCallback){ pinCallback(); pinCallback=null; } } else { document.getElementById('pinErr').textContent=uiText.pinWrong; document.getElementById('pinInput').value=''; document.getElementById('pinInput').focus(); } }
function enterAdmin(){ cancelTileSpeech(); adminPage=cfg.currentPage; adminSection='overview'; adminTileQuery=''; adminTileVisibility='all'; adminSelectedTileIds.clear(); document.getElementById('kids').classList.add('hidden'); const admin=document.getElementById('admin'); admin.classList.remove('hidden'); document.querySelector('.cornerbar').classList.add('hidden'); document.getElementById('parentBtn').textContent=uiText.back||'Back'; renderAdmin(); renderNav(); playScreenTransition(admin); document.getElementById('adminNavOverview').focus(); loadBackups(); loadActivityDashboard(); }
function closeAdmin(){ document.getElementById('admin').classList.add('hidden'); const kids=document.getElementById('kids'); kids.classList.remove('hidden'); document.querySelector('.cornerbar').classList.remove('hidden'); document.getElementById('parentBtn').textContent=cfg.parentLabel||'Parent'; focusedTileIndex=0; renderAll(); playScreenTransition(kids,true); if(typeof recarregarTilesSeOConfigMudou==='function') recarregarTilesSeOConfigMudou(); }
function shutdownNow(){ if(cfg.pinConfigured){ requestPin(() => { fetch('/shutdown',{method:'POST'}).catch(()=>{}); }); return; } fetch('/shutdown',{method:'POST'}).catch(()=>{}); }
function exitKids(){ if(cfg.pinConfigured){ requestPin(() => { fetch('/exit-kids',{method:'POST'}).catch(()=>{}); }); return; } fetch('/exit-kids',{method:'POST'}).catch(()=>{}); }

const ALL_THEMES=[
  {id:'benikids',type:'world',img:'/themes/benikids.svg'},
  {id:'rosa',type:'color',gradient:'linear-gradient(180deg,#ffd6e8,#ffeef6)'},
  {id:'lila',type:'color',gradient:'linear-gradient(180deg,#e3d6ff,#f4eeff)'},
  {id:'blau',type:'color',gradient:'linear-gradient(180deg,#d7ebff,#eef7ff)'},
  {id:'gruen',type:'color',gradient:'linear-gradient(180deg,#d9f7df,#effcf1)'},
  {id:'regenbogen',type:'color',gradient:'linear-gradient(180deg,#ffd6e8,#d7ebff)'},
  {id:'wald',type:'world',img:'/themes/forrest.jpg'},
  {id:'weltraum',type:'world',img:'/themes/space.jpg'},
  {id:'ocean',type:'world',img:'/themes/ocean.jpg'},
  {id:'dinosaurier',type:'world',img:'/themes/dinosaur.jpg'},
  {id:'baustelle',type:'world',img:'/themes/construction-site.jpg'},
  {id:'prinzessin',type:'world',img:'/themes/princess.jpg'},
  {id:'bauernhof',type:'world',img:'/themes/farm.jpg'},
  {id:'katzen',type:'world',img:'/themes/cats.jpg'},
  {id:'hunde',type:'world',img:'/themes/dogs.jpg'},
  {id:'heroi',type:'world',img:'/themes/heroi.svg'},
  {id:'blocos',type:'world',img:'/themes/blocos.svg'},
  {id:'ninja',type:'world',img:'/themes/ninja.svg'},
  {id:'gelo',type:'world',img:'/themes/gelo.svg'},
  {id:'casinha',type:'world',img:'/themes/casinha.svg'},
  {id:'castelo',type:'world',img:'/themes/castelo.svg'},
  {id:'custom',type:'color',gradient:'linear-gradient(180deg,#ffd6e8,#ffeef6)'}
];
const THEME_LABELS={
  de:{benikids:'Benikids',rosa:'Rosa',lila:'Lila',blau:'Blau',gruen:'Grün',regenbogen:'Regenbogen',wald:'Wald',weltraum:'Weltraum',ocean:'Ozean',dinosaurier:'Dinosaurier',baustelle:'Baustelle',prinzessin:'Prinzessin',bauernhof:'Bauernhof',katzen:'Katzen',hunde:'Hunde',heroi:'Spinnenheld',blocos:'Bausteine',ninja:'Ninja-Dojo',gelo:'Eisreich',casinha:'Puppenhaus',castelo:'Zauberschloss',custom:'Eigene Farben'},
  en:{benikids:'Benikids',rosa:'Pink',lila:'Purple',blau:'Blue',gruen:'Green',regenbogen:'Rainbow',wald:'Forest',weltraum:'Space',ocean:'Ocean',dinosaurier:'Dinosaurs',baustelle:'Construction',prinzessin:'Princess',bauernhof:'Farm',katzen:'Cats',hunde:'Dogs',heroi:'Herói Aranha',blocos:'Blocos de Montar',ninja:'Dojo Ninja',gelo:'Reino do Gelo',casinha:'Casinha Mágica',castelo:'Castelo Encantado',custom:'Custom'},
  pt:{benikids:'Benikids',rosa:'Rosa',lila:'Lilás',blau:'Azul',gruen:'Verde',regenbogen:'Arco-íris',wald:'Floresta',weltraum:'Espaço',ocean:'Oceano',dinosaurier:'Dinossauros',baustelle:'Construção',prinzessin:'Princesa',bauernhof:'Fazenda',katzen:'Gatinhos',hunde:'Cachorrinhos',heroi:'Herói Aranha',blocos:'Blocos de Montar',ninja:'Dojo Ninja',gelo:'Reino do Gelo',casinha:'Casinha Mágica',castelo:'Castelo Encantado',custom:'Cores próprias'}
};
function interfaceLanguage(){ const language=(cfg&&cfg.language)||'en'; return language==='de'||language==='pt'?language:'en'; }
function themeLabel(id){ return THEME_LABELS[interfaceLanguage()][id]||id; }
function openThemePicker(){ document.getElementById('themeOverlay').classList.remove('hidden'); renderThemeChooser(); requestAnimationFrame(()=>{ const first=document.querySelector('#themeChooser .theme-thumb'); if(first) first.focus(); }); }
function closeThemePicker(){
  document.getElementById('themeOverlay').classList.add('hidden');
  updateThemeDisplay();
  const ctp=document.getElementById('customThemePanel');
  const isCustom=(document.getElementById('cfgTheme').value||'')==='custom';
  ctp.style.display=isCustom?'grid':'none';
  renderAppearancePreview();
  document.getElementById('openThemeBtn').focus();
}
function updateThemeDisplay(){ const id=document.getElementById('cfgTheme').value; document.getElementById('themeDisplay').textContent=themeLabel(id); }
function renderThemeChooser(){
  const container=document.getElementById('themeChooser');
  const current=document.getElementById('cfgTheme').value;
  container.innerHTML='';
  for(const t of ALL_THEMES){
    const el=document.createElement('button');
    el.type='button';
    el.className='theme-thumb'+(t.id===current?' active':'');
    el.setAttribute('aria-label',themeLabel(t.id));
    el.setAttribute('aria-pressed',t.id===current?'true':'false');
    el.style.background=t.type==='color'?t.gradient:'url('+t.img+') center/cover no-repeat';
    el.onclick=()=>{ document.getElementById('cfgTheme').value=t.id; renderThemeChooser(); closeThemePicker(); };
    const lbl=document.createElement('div');
    lbl.className='thumb-label';
    lbl.textContent=themeLabel(t.id);
    el.appendChild(lbl);
    container.appendChild(el);
  }
}

// Benikids (Windows): filtro de DNS. O estado mora no registro, não na configuração.
let dnsFamiliaPronto=false;
let dnsFamiliaOcupado=false;
async function carregarFiltroInternet(){
  if(dnsFamiliaPronto||dnsFamiliaOcupado||!features.dnsFamiliaAvailable) return;
  const row=document.getElementById('dnsFamiliaRow');
  const box=document.getElementById('cfgDnsFamilia');
  if(!row||!box) return;
  try{
    const r=await fetch('/api/dns-familia',{cache:'no-store',credentials:'same-origin'});
    if(!r.ok) return;
    const data=await r.json();
    box.checked=!!data.ligado;
    dnsFamiliaPronto=true;
    const msg=document.getElementById('dnsFamiliaMsg');
    if(msg && !data.configurado){
      msg.hidden=false;
      msg.textContent='Ainda desligado neste computador. Marque para ligar: o Windows pede a senha de um administrador.';
    }
  }catch(e){}
}
document.addEventListener('change',async event=>{
  if(!event.target||event.target.id!=='cfgDnsFamilia') return;
  const box=event.target;
  const msg=document.getElementById('dnsFamiliaMsg');
  const quer=box.checked;
  box.disabled=true;
  dnsFamiliaOcupado=true;
  if(msg){ msg.hidden=false; msg.textContent='O Windows está pedindo a senha de um administrador...'; }
  try{
    const r=await fetch('/api/dns-familia',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({ligado:quer})});
    let data={};
    try{ data=await r.json(); }catch(e){}
    if(!r.ok||data.status!=='ok'){
      box.checked=!quer;
      if(msg) msg.textContent=data.message||'Não deu para mudar o filtro (senha cancelada ou erro).';
    }else{
      box.checked=!!data.ligado && !data.naoLigou;
      dnsFamiliaPronto=true;
      if(msg) msg.textContent=data.aviso||(data.naoLigou
        ?'O filtro não ligou. A internet ficou como estava. Pode tentar de novo.'
        :(box.checked
          ?'Filtro ligado. Vale para as redes deste computador, mesmo depois de Sair.'
          :'Filtro desligado. As redes voltaram ao DNS que tinham antes. Rede sem esse registro fica no automático.'));
    }
  }catch(e){
    box.checked=!quer;
    if(msg) msg.textContent='Não deu para mudar o filtro.';
  }
  box.disabled=false;
  dnsFamiliaOcupado=false;
});

// Benikids (Windows): instalar os apps do catálogo que faltam
document.addEventListener('click',async event=>{
  const button=event.target.closest&&event.target.closest('#catalogInstallBtn');
  if(!button) return;
  const msg=document.getElementById('catalogInstallMsg');
  button.disabled=true;
  try{
    const r=await fetch('/api/catalogo/instalar',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    if(msg) msg.textContent=r.ok?'A janela de instalação foi aberta.':'Não deu para começar a instalação.';
  }catch(e){
    if(msg) msg.textContent='Não deu para começar a instalação.';
  }
  setTimeout(()=>{button.disabled=false;},5000);
});

document.addEventListener('click', async ev => {
  if (!ev.target || ev.target.id !== 'telemetryPreviewLink') return;
  ev.preventDefault();
  const pre = document.getElementById('telemetryPreview');
  if (!pre.hidden) { pre.hidden = true; return; }
  try {
    const r = await fetch('/api/telemetria/previa', { credentials: 'same-origin' });
    pre.textContent = r.ok ? JSON.stringify(await r.json(), null, 2) : 'Não deu para montar a prévia agora.';
  } catch (e) { pre.textContent = 'Não deu para montar a prévia agora.'; }
  pre.hidden = false;
});

document.addEventListener('click', async ev => {
  if (!ev.target || ev.target.id !== 'telemetryDeleteLink') return;
  ev.preventDefault();
  if (!confirm('Pedir para apagar tudo o que este computador já enviou (computador e uso das crianças)?')) return;
  const pre = document.getElementById('telemetryPreview');
  try {
    const r = await fetch('/api/telemetria/apagar', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    pre.textContent = r.ok ? 'Pedido enviado: os dados enviados por este computador serão apagados.' : 'Não deu para enviar o pedido agora (sem internet?). Tente de novo depois.';
  } catch (e) { pre.textContent = 'Não deu para enviar o pedido agora. Tente de novo depois.'; }
  pre.hidden = false;
});
