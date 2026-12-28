'use strict';
const lab=JSON.parse(document.getElementById('data').textContent);
const main=document.getElementById('main');
const keys=['A','B','C'];
const models={A:'Tabular',B:'Atributos de grafo',C:'Relacional',blind:'C sem pesos'};
const months='jan fev mar abr mai jun jul ago set out nov dez'.split(' ');
const scenarios={
  controle:['Sem transmissão','Cada fundo sofre choques próprios. Nenhum choque passa para outro fundo.'],
  transmissao:['Com transmissão','Um choque primário soma 8,5 p.p. à inadimplência de um vizinho três meses depois, se ambos têm ao menos 25% no mesmo cedente.'],
  alerta:['Alerta dirigido','Exemplo construído após os dois primeiros. Um salto artificial de 16 p.p. no fundo com exposição de 70% antecipa um choque de 8,5 p.p. em dois vizinhos, três meses depois.']
};
const state={page:'real',scenario:'transmissao',month:0,focus:null,hidden:new Set(),show:false,year:'test',capacity:24,rank:'C',realCut:'stress'};
const number=(x,n=3)=>Math.abs(x).toLocaleString('pt-BR',{minimumFractionDigits:n,maximumFractionDigits:n});
const sign=(x,n=3)=> (Math.abs(x)<.5*10**(-n)?'':x<0?'−':'+')+number(x,n);
const fmt=(x,n=3)=>(x<0?'−':'')+number(x,n);
const pct=(x,n=1)=>fmt(100*x,n)+'%';
const pp=(x,n=1)=>sign(x*100,n)+' p.p.';
const count=x=>fmt(x,0);
const ci=arr=>arr.map(x=>sign(x)).join(' a ');
const fund=i=>'F'+String(i+1).padStart(3,'0');
const ced=i=>'C'+String(i).padStart(3,'0');
const md=(m,add=0)=>{let [yr,num]=m.split('-').map(Number);num+=add-1;return months[num%12]+'/'+(yr+Math.floor(num/12))};
const data=()=>lab[state.scenario], month=()=>data().months[state.month];
const arrow='<svg width="17" height="17" aria-hidden="true" viewBox="0 0 20 20" fill="none"><path d="M3 10h14m-6-6 6 6-6 6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const next=(page,label,secondary=false)=>`<button data-go="${page}" class="btn ${secondary?'secondary':''}">${label} ${arrow}</button>`;
const mark=k=>`<span class="mark ${k}">${k==='blind'?'C′':k}</span>`;
const label=k=>`<span class="label">${mark(k)}<span class="modelname">${models[k]}</span></span>`;
const meta=(s,sim=false)=>`<div class="eyebrow"><span class="tag ${sim?'sim':''}">${sim?'Dados sintéticos':'Dados reais'}</span>${s}</div>`;
const section=(name,details='')=>`<div class="sectionhead"><h2>${name}</h2>${details}</div>`;
const opts=(items,selected)=>items.map(([v,n])=>`<option value="${v}" ${v==selected?'selected':''}>${n}</option>`).join('');
const tabs=(field,options,selected)=>`<div class="seg">${options.map(([v,n])=>`<button data-field="${field}" data-val="${v}" aria-pressed="${selected==v}">${n}</button>`).join('')}</div>`;
const goRow=(caption,action)=>`<div class="goline"><div>${caption}</div>${action}</div>`;
function illustration(){
 const pts=[[42,118],[70,42],[90,181],[125,105],[169,40],[185,198],[234,80],[230,155],[284,25],[320,122],[303,210],[387,64],[410,164],[462,105],[460,216],[12,72],[352,190],[180,144],[376,6],[505,32],[501,154],[113,231],[260,227],[420,15],[55,226]];
 const edges='15-1 0-1 0-2 0-3 1-3 1-4 2-3 2-5 2-21 3-4 3-17 4-6 4-8 4-17 5-17 5-7 5-21 5-22 6-7 6-8 6-17 7-9 7-17 7-10 8-9 8-11 8-18 9-10 9-11 9-16 10-16 10-22 11-12 11-13 11-18 11-23 12-13 12-14 12-16 13-19 13-20 13-23 14-16 14-20 15-0 16-7 18-23 19-23 20-12 21-24 24-2';
 return `<svg class="heroart" viewBox="0 0 520 245" role="img" aria-label="Esquema ilustrativo de dois fundos ligados por um cedente em comum">
 <defs><pattern id="dots" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="0.8" fill="#a7c6b9"/></pattern><radialGradient id="wash"><stop stop-color="white"/><stop offset="100%" stop-color="black"/></radialGradient><mask id="f"><ellipse cx="260" cy="123" rx="265" ry="135" fill="url(#wash)"/></mask></defs>
 <rect x="0" y="0" width="520" height="245" fill="url(#dots)" mask="url(#f)"/>
 <g stroke="#95b9ac" stroke-width="1" opacity=".67">${edges.split(' ').map(e=>{let [a,b]=e.split('-');return `<path d="M${pts[a]}L${pts[b]}"/>`}).join('')}</g>
 ${pts.map(([x,y],i)=>[3,6,9].includes(i)?'':i%4===1?`<rect x="${x-5}" y="${y-5}" width="10" height="10" fill="#90b4a3" transform="rotate(45 ${x} ${y})"/>`:`<circle cx="${x}" cy="${y}" r="${i%3+2.8}" fill="${i%4===0?'#7ca496':'#bdcfc3'}"/>`).join('')}
 <path d="M125 105 234 80 320 122 410 164" stroke="#127a5c" stroke-width="2.5" fill="none"/>
 ${[[125,105],[320,122],[410,164]].map(([x,y],i)=>`<g transform="translate(${x} ${y})"><circle r="${i===2?14:25}" fill="#dcf2e7" stroke="#9ad5bd"/><circle r="${i===2?8:16}" fill="${i===0?'#123f38':'#188561'}"/><circle r="4.5" fill="#d5f8af"/></g>`).join('')}
 <g transform="translate(234 80) rotate(45)"><rect x="-17" y="-17" width="34" height="34" rx="4" fill="#f8fcdf" stroke="#a5c772"/><rect x="-11" y="-11" width="22" height="22" rx="2" fill="#c7f180" stroke="#42774d" stroke-width="2"/></g>
 <g font-family="system-ui,sans-serif" font-size="13" text-anchor="middle" fill="#123f38" font-weight="700" stroke="#f6f7f2" stroke-width="6" paint-order="stroke"><text x="114" y="148">FIDC</text><text x="230" y="42">Cedente</text><text x="324" y="165">Vizinho</text></g></svg>`
}
function scoreboard(metrics,real=false){
 return `<table class="metrics"><thead><tr><th>Modelo</th><th>Gini</th><th>KS</th><th>PR-AUC</th>${real?'':'<th>Δ Gini vs. A</th>'}</tr></thead><tbody>${keys.map(k=>{
 let m=metrics[k];return `<tr><td>${label(k)}</td>${m?`<td><strong>${fmt(m.gini,real?3:4)}</strong></td><td>${fmt(m.ks)}</td><td>${fmt(m.ap)}</td>${real?'':`<td>${k==='A'?'—':sign(m.gini-metrics.A.gini,4)}</td>`}`:'<td colspan="3" class="muted missing">Fora do estudo original</td>'}</tr>`
 }).join('')}</tbody></table>`
}
function interval(delta,range,caption,desc,ref=false){
 const lo=ref?-.008:Math.min(-.005,range[0]-.004),hi=ref?.024:Math.max(.025,range[1]+.004);
 const pos=x=>100*(x-lo)/(hi-lo)+'%';
 const pass=delta>=.020&&range[0]>0;
 return `<div class="card dark interval"><div class="sectionhead"><span class="caps">${caption}</span><span class="chip">${pass?'Atingiu o critério':'Abaixo do critério'}</span></div>
 <div class="big">${sign(delta)}</div><div class="subdark">IC 95% &nbsp; ${ci(range)}</div>
 <div class="axis" role="img" aria-label="Ganho de Gini ${sign(delta)}, intervalo de 95% de ${ci(range)}, mínimo exigido +0,020.">
 <div class="axisline"></div><i class="grid0" style="left:${pos(0)}"><em>zero</em><span>0</span></i><i class="gridcut" style="left:${pos(.02)}"><em>mínimo</em><span>+0,020</span></i>
 <div class="band" style="left:${pos(range[0])};width:${pos(range[1]+lo-range[0])}"></div><div class="pin" style="left:${pos(delta)}"></div></div>
 <div class="darkfoot">${desc}</div></div>`
}
function real(){
 return `<div class="hero"><div>${meta('FIDCs &nbsp; / &nbsp; Estudo de 10 dez 2026')}
 <h1>O risco aparece primeiro no vizinho?</h1>
 <p class="lead">Nos FIDCs que compartilham cedentes, o estresse dos vizinhos estava associado a mais atrasos. Mas a rede não melhorou a previsão além do histórico do próprio fundo.</p></div>${illustration()}</div>
 <div class="grid mainpair">${interval(-.001,[-.004,.002],'Ganho de Gini · B − A','O intervalo inclui zero e fica inteiro abaixo do ganho mínimo de 0,020. A hipótese falhou no teste pré-registrado.',true)}
 <div class="card"><div class="sectionhead"><h2>Teste fora da amostra</h2><span class="small">jan/2024 – mar/2026</span></div>
 <div class="stats"><div><b>51.827</b>fundo-mês</div><div><b>2.949</b>fundos</div><div><b>24,9%</b>com evento</div></div>
 ${scoreboard({A:{gini:.610,ks:.475,ap:.551},B:{gini:.609,ks:.475,ap:.548}},true)}
 <div class="note">Evento = alta de pelo menos 5 p.p. na inadimplência entre os meses m+2 e m+7, em relação a m.</div></div></div>
 ${goRow('<b>E se o modelo aprendesse com cada ligação?</b><span>Compare as três abordagens em cenários sintéticos.</span>',next('experiments','Comparar modelos'))}
 <div class="grid equal"><div class="card">${section('Sinal bruto',tabs('realCut',[['stress','Estresse'],['links','Conexões']],state.realCut))}
 <p>Taxa de evento por grupo no teste. Recortes exploratórios, feitos depois do resultado.</p>
 ${(state.realCut==='stress'?[['Terço menos estressado',.252],['Terço mais estressado',.345]]:[['Sem vizinhos',.24],['Com vizinhos',.284]]).map(([s,n])=>`<div class="raw"><div>${s}</div><div class="track"><i style="width:${n*100}%"></i></div><b>${pct(n)}</b></div>`).join('')}
 <div class="note">${state.realCut==='stress'?'Grupos pela variação média em três meses da inadimplência dos vizinhos. A diferença bruta é de 9,3 p.p.':'45% dos registros nomeavam um cedente com CNPJ. Só 21% tinham um vizinho observável.'}</div></div>
 <div class="card">${section('Por que manter o baseline?')}
 <p>A já considera atrasos, sua trajetória e a composição da carteira. Acrescentar quatro estatísticas dos vizinhos em B não melhorou o ranking dos fundos.</p>
 <p>Os informes disponíveis trazem a última versão e só os maiores cedentes. Retificações podem introduzir informação futura. A associação também pode refletir gestão ou estratégia comuns.</p>
 <button class="textbtn" data-go="method">Ver protocolo e sensibilidades ${arrow}</button></div></div>`
}

function scenario(title,tip){
 return `<div class="subhero compact"><div>${meta('Experimento independente',true)}<h1>${title}</h1><p class="lead">${tip}</p></div></div>
 <div class="scenario"><div>${tabs('scenario',Object.entries(scenarios).map(([k,v])=>[k,v[0]]),state.scenario)}</div><div class="explain">${scenarios[state.scenario][1]}</div></div>`
}
function experiments(){
 const s=data().summary;
 const sectionData=state.year==='test'?s.test:s.years[state.year];
 const m=s.test.metrics, delta=m.C.gini-m.A.gini;
 const compare=(x,y)=>`<div class="diff"><span>${x} − ${y==='blind'?'C sem pesos':y}</span><b>${sign(m[x].gini-m[y].gini,4)}</b><span>${s.ci[x+'-'+y].map(x=>sign(x,4)).join(' a ')}</span></div>`;
 return `${scenario('O que o modelo aprende com a rede?','Os três modelos usam as mesmas linhas e datas em cada cenário. Aqui, A e B usam redes neurais pequenas. No estudo da CVM, ambos usaram LightGBM.')}
 <div class="grid mainpair">${interval(delta,s.ci['C-A'],'Δ Gini · C − A · total',s.ci['C-A'][0]<=0?'O intervalo inclui zero. O ganho é incerto. Usamos o mínimo do estudo apenas como referência.':'O intervalo está acima de zero, mas o ganho pontual fica abaixo de 0,020. O sinal foi inserido de propósito.')}
 <div class="card">${section('Desempenho',tabs('year',[['test','Total'],['2024','2024'],['2025','2025'],['2026','2026']],state.year))}
 <div class="small pad">${count(sectionData.n)} fundo-mês &nbsp; · &nbsp; ${pct(sectionData.rate)} com evento ${state.year==='2026'?' · jan–mar':''}</div>
 <div class="mobilelegend">A · Tabular &nbsp; B · Grafo &nbsp; C · Relacional</div><div class="tablewrap">${scoreboard(sectionData.metrics)}</div>
 <div class="note">${state.year==='test'?'6.240 linhas de treino e 6.480 de teste. Dos 240 fundos, 160 têm vizinhos e 80 usam o histórico próprio.':'O recorte anual afeta apenas a tabela. Os intervalos usam os 27 meses de teste.'}</div></div></div>
 ${goRow('<b>Qual vizinho muda o score?</b><span>Desligue um caminho e recalcule a previsão do fundo.</span>',next('graph','Explorar o grafo'))}
 <div class="grid equal"><div class="card">${section('O que muda entre os modelos?')}
 <div class="model"><div>${mark('A')}</div><div><b>Histórico do fundo</b><span>Dez variáveis próprias, incluindo concentração e número de cedentes. Este score fica fixo.</span></div></div>
 <div class="model"><div>${mark('B')}</div><div><b>Estatísticas da vizinhança</b><span>Adiciona a A uma correção com quatro agregados. Cada vizinho entra uma vez.</span></div></div>
 <div class="model"><div>${mark('C')}</div><div><b>Mensagens aprendidas</b><span>Adiciona a A uma correção por caminho. O modelo aprende a combinar o atraso do vizinho e as exposições dos dois fundos.</span></div></div></div>
 <div class="card">${section('Quanto vale saber a exposição?')}
 <p>Retreinamos C sem as duas exposições nas mensagens. O Gini dessa versão foi <b>${fmt(m.blind.gini)}</b>. Compare os ganhos no teste completo.</p>
 <div class="diff head"><span>Comparação</span><span>Δ Gini</span><span>IC 95% por fundo</span></div>
 ${compare('B','A')}${compare('C','A')}${compare('C','B')}${compare('C','blind')}
 <div class="note">1.000 reamostragens pareadas por fundo. Comparações exploratórias, sem ajuste por múltiplos testes. O cenário de alerta tem um sinal artificialmente visível.</div></div></div>`
}
function chooseExample(){
 const rows=month().rows;
 // Selection uses only scores, paths and information available at m. Never inspect y or rise.
 state.focus=rows.map((r,i)=>[i,prob(r,'C')-prob(r,'A')]).sort((a,b)=>b[1]-a[1]||a[0]-b[0])[0][0];
 resetMask();
}
function resetMask(){state.hidden=new Set(); state.show=false}
function periodSelect(){return `<label>Competência<select id="month" aria-label="Competência">${opts(data().months.map((m,j)=>[j,md(m.month)]),state.month)}</select></label>`}
function plot(rows,r,i,p){
 const edges=r[7];
 if(!edges.length)return `<div class="empty"><div class="alone">${fund(i)}</div><h3>Sem vizinhos observáveis</h3><p>${r[8]?'Este fundo tem um cedente exclusivo.':'Nenhum cedente identificado neste mês.'} Sem mensagens, B e C usam o score de A.</p><button class="btn secondary" data-action="example">Mostrar um fundo conectado</button></div>`;
 const origins=[...new Set(edges.map(e=>e[1]))];
 const pathGroups=origins.map(c=>edges.map((e,k)=>e[1]===c?k:-1).filter(k=>k>=0));
 const rightY=[92,257], yOf=n=>37+n*55;
 const coords=pathGroups.flat().map((k,n)=>[k,yOf(n)]);
 const path=(a,b,c,d,disabled,w)=>`<path d="M${a} ${b} C${a+70} ${b} ${c-70} ${d} ${c} ${d}" fill="none" stroke="${disabled?'#a9b9b1':'#58a888'}" opacity="${disabled?.6:.86}" stroke-width="${disabled?1.4:w}" ${disabled?'stroke-dasharray="4 5"':''}/>`;
 return `<svg class="network" viewBox="0 0 600 350" aria-label="Grafo do fundo ${fund(i)}. Selecione seus vizinhos para retirar ou restaurar mensagens.">
 ${origins.map((c,g)=>path(301,rightY[g],507,175,pathGroups[g].every(k=>state.hidden.has(k)),1.4+edges[pathGroups[g][0]][2]/11)).join('')}
 ${coords.map(([k,y])=>path(140,y,301,rightY[origins.indexOf(edges[k][1])],state.hidden.has(k),1.4+edges[k][3]/11)).join('')}
 ${coords.map(([k,y])=>{const [j,c,si,sj]=edges[k],disabled=state.hidden.has(k);return `<g class="peer ${disabled?'off':''}" role="button" tabindex="0" data-edge="${k}" aria-pressed="${!disabled}" aria-label="${fund(j)} via ${ced(c)}, participação de ${sj}%, variação ${pp(rows[j][1])}">
 <title>${fund(j)} por ${ced(c)} · Δ3 ${pp(rows[j][1])} · contribuição atual de ${sign(p.msg[k])} no logit de C</title>
 <rect x="8" y="${y-22}" width="134" height="44" rx="11"/>
 <circle cx="26" cy="${y}" r="6" fill="${disabled?'#a9b9b1':rows[j][1]>=.05?'#d57445':'#148465'}"/>
 <text x="41" y="${y+5}" class="nodeid">${fund(j)}</text><text x="128" y="${y+5}" text-anchor="end" class="weight">${sj}%</text>
 <text x="153" y="${y+(y===rightY[0]||y===rightY[1]?-9:15)}" class="edgeinfo">${disabled?'oculto':sign(rows[j][1]*100,1)}</text></g>`}).join('')}
 ${origins.map((c,g)=>`<g class="hub" tabindex="0" role="button" data-hub="${c}" aria-label="Alternar todos os caminhos por ${ced(c)}" aria-pressed="${pathGroups[g].every(k=>state.hidden.has(k))?'false':pathGroups[g].some(k=>state.hidden.has(k))?'mixed':'true'}">
 <rect x="272" y="${rightY[g]-29}" width="58" height="58" rx="9" transform="rotate(45 301 ${rightY[g]})" fill="${pathGroups[g].every(k=>state.hidden.has(k))?'#e5ebe6':'#dcf6aa'}" stroke="#5a8454" stroke-width="1.4"/>
 <text x="301" y="${rightY[g]+5}" class="nodeid" text-anchor="middle">${ced(c)}</text>
 <text x="370" y="${rightY[g]+(g?1:6)}" class="weight">${edges[pathGroups[g][0]][2]}%</text></g>`).join('')}
 <circle cx="515" cy="175" r="61" fill="#e5f4e9" stroke="#aad1ba"/><circle cx="515" cy="175" r="51" fill="#123f38"/>
 <text x="515" y="172" class="focusid" text-anchor="middle">${fund(i)}</text><text x="515" y="193" text-anchor="middle" class="focusval">d ${pct(r[0])}</text>
 </svg>`
}
function graph(){
 if(state.focus===null)chooseExample();
 const {rows,month:m}=month(),i=state.focus,r=rows[i],p=infer(data(),rows,i,state.hidden);
 const active=r[7].length-state.hidden.size;
 const opt=rows.map((v,j)=>[j,fund(j)+(v[7].length?'':' · isolado')]);
 const best=rows.every(rr=>prob(rr,'C')-prob(rr,'A')<=prob(r,'C')-prob(r,'A'));
 return `${scenario('Como cada ligação muda a previsão?','Oculte vizinhos ou cedentes para recalcular o score. O histórico do fundo fica fixo.')}
 <div class="controls">${periodSelect()}<label>Fundo em análise<select id="focus">${opts(opt,i)}</select></label>
 <button data-action="example" class="btn secondary">Maior alta de C sobre A</button>
 <div class="small push">Decisão em <b>${md(m,1)}</b> &nbsp; · &nbsp; Alvo de <b>${md(m,2)} a ${md(m,7)}</b></div></div>
 <div class="grid graphgrid"><div class="card graphcard">
 <div class="sectionhead"><h2>${fund(i)} <span class="faint">/</span> ${md(m)}</h2><div class="small">${active} de ${r[7].length} caminhos ativos</div></div>
 <div class="plotlabels caps"><span>Vizinhos</span><span>Cedentes</span><span>Fundo</span></div>
 ${plot(rows,r,i,p)}
 <div class="legend"><span><i></i> Δ em 3 meses (p.p.)</span><span><i class="hot"></i> Δ ≥ 5 p.p.</span><span>Espessura e % indicam exposição</span></div>
 <div class="actions"><button class="btn secondary" data-action="off" ${active===0?'disabled':''}>Ocultar todos</button><button class="textbtn" data-action="reset" ${!state.hidden.size?'disabled':''}>Restaurar caminhos</button></div></div>
 <div class="card scorecard">${section('Score de evento','<span class="small">0 a 100%</span>')}
 ${keys.map(k=>`<div class="scorerow"><div class="between">${label(k)}<b>${pct(p[k])}</b></div><div class="track"><i class="${k}" style="width:${pct(p[k],4).replace(',','.')}"></i></div>${k==='A'?'':`<div class="small">${pp(p[k]-p.A)} vs. A ${state.hidden.size?' · '+pp(p[k]-prob(r,k))+' vs. completo':''}</div>`}</div>`).join('')}
 <div class="minibox"><b>${p.agg.length?p.agg[0]:0} ${p.agg[0]===1?'vizinho distinto':'vizinhos distintos'}</b><p>${p.agg.length?'Δ médio de '+pp(p.agg[1])+' e máximo de '+pp(p.agg[2])+' Atraso médio de '+pct(p.agg[3])+'.':'Sem informação da rede, os três scores coincidem.'}</p>
 <div class="small">Correção de C no logit &nbsp; <b>${sign(p.c)}</b></div></div>
 <button data-action="reveal" class="textbtn" aria-expanded="${state.show}">${state.show?'Ocultar desfecho':'Revelar desfecho'} ${arrow}</button>
 ${state.show?`<p class="outcome"><b>${r[3]?'Houve evento':'Sem evento'}.</b> Variação máxima de ${pp(r[4])} entre m+2 e m+7. Ocultar mensagens não altera esse desfecho.</p>`:''}
 </div></div>
 <div class="note">${best?'Exemplo extremo selecionado pela maior alta de C sobre A no mês, sem consultar o desfecho. ':''}Scores sem calibração externa. Ocultar caminhos só afeta esta previsão. As métricas de teste e a triagem preservam todos os caminhos.</div>
 ${r[7].length?`<details class="card"><summary>Auditar as mensagens de ${fund(i)}</summary><p>Contribuição de cada caminho na escala de log-odds. C soma as mensagens normalizadas ao logit de A. Ao remover um caminho, a normalização dos demais também muda.</p><div class="tablewrap"><table><thead><tr><th>Vizinho</th><th>Cedente</th><th>Exp. vizinho</th><th>Exp. fundo</th><th>Δ3 vizinho</th><th>Mensagem</th></tr></thead><tbody>${r[7].map(([j,c,si,sj],k)=>`<tr><td><button class="textbtn" data-edge="${k}">${fund(j)} ${state.hidden.has(k)?'＋':'−'}</button></td><td>${ced(c)}</td><td>${sj}%</td><td>${si}%</td><td>${pp(rows[j][1])}</td><td>${state.hidden.has(k)?'oculto':sign(p.msg[k])}</td></tr>`).join('')}</tbody></table></div></details>`:''}
 ${goRow('<b>Como distribuir o tempo da equipe?</b><span>Compare o que cada modelo identifica com a mesma capacidade de revisão.</span>',next('queue','Simular triagem'))}`
}
function queue(){
 const {months}=data(), t=triage(months,state.capacity),rows=month().rows;
 const dif=t.C.tp-t.A.tp, order=ranking(rows,state.rank);
 const rankA=ranking(rows,'A'), rankB=ranking(rows,'B'), rankC=ranking(rows,'C');
 return `${scenario('Quais fundos revisar primeiro?','Todo mês, cada modelo prioriza os fundos com o maior score. Ajuste a capacidade para comparar eventos capturados e falsos alertas ao longo de 27 meses.')}
 <div class="grid queuegrid">
 <div class="card dark"><span class="caps">Capacidade de revisão mensal</span>
 <div class="big">${state.capacity} <span>/ 240 fundos</span></div>
 <label for="capacity" class="subdark">${pct(state.capacity/240)} da carteira</label>
 <input type="range" aria-label="Fundos revisados por mês" id="capacity" min="1" max="120" value="${state.capacity}" step="1">
 <div class="between subdark"><span>1 fundo</span><span>120 fundos</span></div>
 <div class="darkfoot"><strong>${dif===0?'Mesmo total de eventos':Math.abs(dif)+' eventos a '+(dif>0?'mais':'menos')}</strong> com C em relação a A, nas mesmas ${count(t.A.alerts)} revisões.</div></div>
 <div class="card">${section('Resultado da triagem','<span class="small">jan/2024 – mar/2026</span>')}
 <p>${count(t.A.total)} eventos em 6.480 observações. Cada fundo pode gerar alertas em vários meses.</p>
 <div class="mobilelegend">A · Tabular &nbsp; B · Grafo &nbsp; C · Relacional</div><div class="tablewrap"><table class="queue"><thead><tr><th>Modelo</th><th>Acertos</th><th>Falsos alertas</th><th>Precisão</th><th>Captura</th></tr></thead><tbody>
 ${keys.map(k=>`<tr><td>${label(k)}</td><td><b>${count(t[k].tp)}</b></td><td>${count(t[k].alerts-t[k].tp)}</td><td>${pct(t[k].precision)}</td><td>${pct(t[k].recall)}</td></tr>`).join('')}</tbody></table></div>
 <div class="note">Precisão é a fração dos alertas com evento. Captura é a fração de todos os eventos identificados. Custos, perdas evitadas e retorno financeiro não foram estimados.</div></div></div>
 <div class="card list"><div class="sectionhead"><h2>Fila de ${md(month().month)}</h2><div class="controls">${periodSelect()}<label>Ordenar por<select id="rank">${opts(keys.map(k=>[k,k+' · '+models[k]]),state.rank)}</select></label></div></div>
 <p>${t[state.rank].counts[state.month]} acertos em ${state.capacity} revisões. Selecione um fundo para explorar suas ligações. A última coluna usa o desfecho observado depois da decisão.</p>
 <div class="tablewrap scrolltable"><table><thead><tr><th>Posição</th><th>Fundo</th><th>A · Tabular</th><th>B · Grafo</th><th>C · Relacional</th><th>Evento</th></tr></thead><tbody>
 ${order.slice(0,state.capacity).map((j,k)=>`<tr><td>${k+1}</td><td><button class="textbtn" data-row="${j}">${fund(j)} ${arrow}</button></td>
 ${keys.map((model,ix)=>`<td class="${model===state.rank?'bold':''}">${pct(prob(rows[j],model))} <span class="place">#${[rankA,rankB,rankC][ix].indexOf(j)+1}</span></td>`).join('')}
 <td>${rows[j][3]?'<span class="event">Sim</span>':'Não'}</td></tr>`).join('')}
 </tbody></table></div><div class="note">Desempate pelo identificador do fundo. A fila usa os caminhos completos, mesmo que algum tenha sido ocultado no grafo.</div></div>
 ${goRow('<b>Antes de um piloto com dados reais</b><span>Fixe a capacidade e o critério de adoção antes de olhar os resultados.</span>',next('method','Revisar método'))}`
}
function method(){
 const line=(h,p)=>`<div class="point"><b>${h}</b><p>${p}</p></div>`;
 return `<div class="subhero"><div class="eyebrow">Protocolo &nbsp; / &nbsp; FIDC</div><h1>O que era conhecido na decisão?</h1><p class="lead">A competência m descreve a carteira. O informe fica disponível em m+1 por hipótese. O alvo começa em m+2 para dar tempo de agir.</p></div>
 <div class="card timeline">${section('Corte temporal comum','<span class="small">jan/2021 a out/2026</span>')}
 <div class="strip"><i></i><i></i><i></i><i></i></div>
 <div class="steps"><div><b>Treino</b>abr/2021 – mai/2023</div><div><b>Sem novas amostras</b>jun – dez/2023</div><div><b>Teste</b>jan/2024 – mar/2026</div><div><b>Fechamento dos alvos</b>abr – out/2026</div></div>
 <p>O último alvo de treino termina em dez/2023. O primeiro mês de teste é jan/2024. Os mesmos fundos podem reaparecer. O protocolo mede generalização no tempo, sem exigir fundos inéditos.</p>
 <div class="formula">Evento = 1 se máx. [ d(m+k) − d(m) ] ≥ 0,05 &nbsp; · &nbsp; k = 2, 3, 4, 5, 6, 7</div>
 <p>d é o saldo vencido dividido pela soma de vencidos e a vencer. Exige-se d em m e m−3, recebíveis de ao menos R$ 10 milhões em m e três ou mais valores futuros disponíveis na janela. O grafo de m é construído antes de exigir desfechos futuros.</p></div>
 <div class="grid equal">
 <div class="card">${meta('Estudo de 10 dez 2026')}<h2>Resultado original preservado</h2>
 ${line('Fonte e amostra','Informes mensais da CVM, tabelas I, V e VI. Treino com 26.278 observações e 25,7% de eventos. Teste com 51.827 observações, 2.949 fundos e 24,9% de eventos. Só entram cedentes com CNPJ de 14 dígitos e participação maior que zero e até 100%.')}
 ${line('Comparação pré-registrada','LightGBM com 400 árvores, taxa 0,03, 31 folhas, mínimo de 100 linhas por folha, amostragens de 80%. Média das sementes 0, 1 e 2. B adiciona a A quatro atributos de rede. O ganho mínimo era 0,020 e o limite inferior do IC precisava superar zero. Gini de 0,610 para 0,609. O teste falhou.')}
 ${line('Sensibilidades sem veredito','Ganho anual de B sobre A próximo de zero em 2024 e 2026, e −0,002 em 2025. Com limiares de 3 e 10 p.p., +0,001 em ambos. Sem os cinco maiores cedentes, +0,002. Esse último teste também altera a concentração e o número de cedentes de A.')}
 ${line('Limites','As versões finais podem incluir retificações posteriores. A rede é parcial e pode refletir estratégia ou administração comum. O estudo não identifica causalidade. Usamos os agregados publicados. O estudo original avaliou apenas A e B.')}
 <p class="note">Fonte no projeto · docs/FIDC_CONTAGION.md</p></div>
 <div class="card">${meta('Demonstração local',true)}<h2>Três modelos treinados</h2>
 ${line('A · Histórico próprio','Atraso, variações em 3 e 6 meses, log dos recebíveis, fração vencida há mais de 90 dias, fração a vencer em 30 dias, retenção de risco, maior participação de cedente, número de cedentes e meses informados.')}
 ${line('B · Resumos do grafo','Congela A e aprende uma correção usando contagem de vizinhos distintos, média e máximo da variação de 3 meses e média de atraso atual.')}
 ${line('C · Mensagens por caminho','Para cada vizinho j ligado ao fundo i pelo cedente c, uma rede compartilhada recebe d e Δ3 de j e as participações de i e j em c. Ela aprende uma mensagem escalar. Somam-se as mensagens e divide-se pela raiz do número de caminhos. Essa correção entra no logit de A. Sem caminhos, B e C retornam A.')}
 <div class="formula">j → cedente → i &nbsp; · &nbsp; logit(C) = logit(A) + Σ mensagem / √n</div>
 ${line('Treino','Cada rede tem uma camada oculta com 8 unidades tanh. Perda logística com regularização L2. Medianas, médias e desvios são estimados só no treino. Os identificadores nunca são preditores. As correções B e C usam as previsões de A nas próprias linhas de treino.')}
 </div></div>
 <div class="card list">${section('Como interpretar a demonstração')}
 ${line('Três mundos artificiais','A simulação gera 240 fundos e 70 meses. A cada janeiro, 160 fundos se reorganizam em dois conjuntos de grupos de quatro. Outros 40 têm apenas um cedente exclusivo e 40 não têm ligações. Os dois primeiros cenários compartilham os mesmos sorteios e o mesmo grafo. No segundo, choques primários passam entre exposições ≥ 25% com defasagem de três meses, sem cascata adicional. O terceiro cenário foi acrescentado depois para tornar um alerta visível, com exposição de 70% e um choque antecipado de 16 p.p. É uma hipótese construída, sem calibração à CVM.')}
 ${line('Métricas','A ROC-AUC mede a probabilidade de o modelo colocar um caso com evento acima de outro sem evento, dando meio ponto aos empates. Gini = 2 × ROC-AUC − 1. Gini zero equivale ao acaso e um indica ordenação perfeita. KS é a maior diferença entre as taxas de verdadeiros e falsos positivos. PR-AUC usa precisão média (average precision). Os intervalos são os percentis 2,5 e 97,5 de 1.000 reamostragens pareadas por fundo. Esse procedimento preserva as observações de cada fundo, mas não toda a dependência entre fundos ou choques comuns.')}
 ${line('Decisão para um piloto','Manter A como referência. Obter versões dos informes disponíveis em cada data, medir a cobertura de cedentes, congelar a capacidade mensal e definir o custo de falso alerta com a equipe de crédito. Comparar C com A e B em uma nova janela intocada, com análise por cobertura e custo. Só então testar a fila em paralelo à operação, sem decisões automáticas.')}
 </div>
 ${goRow('<b>Conclusão com dados da CVM</b><span>Os agregados de rede não atingiram o critério. O estudo original avaliou apenas A e B.</span>',next('real','Voltar ao estudo'))}`
}
function render(top=false){
 const opened=main.querySelector('details[open]')!==null;
 main.innerHTML=({real,experiments,graph,queue,method})[state.page]();
 document.querySelectorAll('nav [data-go]').forEach(b=>{
   if(b.dataset.go===state.page)b.setAttribute('aria-current','page');
   else b.removeAttribute('aria-current');
 });
 if(top){window.scrollTo(0,0);main.focus({preventScroll:true})}
 else if(opened&&main.querySelector('details'))main.querySelector('details').open=true;
}
function go(page){
 state.page=page;
 if(page==='graph')resetMask();
 render(true);
}
function update(selector){
 const scroll=window.scrollY;
 render();
 if(selector)document.querySelector(selector)?.focus({preventScroll:true});
 window.scrollTo(0,scroll);
}
document.addEventListener('click',ev=>{
 const e=ev.target.closest('[data-go],[data-field],[data-edge],[data-hub],[data-action],[data-row]');
 if(!e||e.disabled)return;
 const d=e.dataset;
 if(d.go){go(d.go);return}
 if(d.row!==undefined){state.focus=+d.row;go('graph');return}
 if(d.field){
   if(d.field==='scenario'&&d.val!==state.scenario){state.focus=null;resetMask()}
   state[d.field]=d.val;
   update('[data-field="'+d.field+'"][data-val="'+d.val+'"]');return;
 }
 if(d.edge!==undefined){
  const k=+d.edge;
  if(state.hidden.has(k))state.hidden.delete(k);else state.hidden.add(k);
  update((e.closest('details')?'details ':'svg ')+'[data-edge="'+k+'"]');return
 }
 if(d.hub!==undefined){
   const indices=month().rows[state.focus][7].map((p,k)=>p[1]===+d.hub?k:-1).filter(k=>k>=0);
   const on=indices.every(k=>state.hidden.has(k));
   indices.forEach(k=>on?state.hidden.delete(k):state.hidden.add(k));
   update('[data-hub="'+d.hub+'"]');return
 }
 if(d.action==='example')chooseExample();
 if(d.action==='reveal')state.show=!state.show;
 if(d.action==='reset')state.hidden.clear();
 if(d.action==='off')state.hidden=new Set(month().rows[state.focus][7].map((p,k)=>k));
 update('[data-action="'+d.action+'"]');
});
document.addEventListener('keydown',ev=>{
 if((ev.key==='Enter'||ev.key===' ')&&ev.target.matches('svg [role=button]')){
   ev.preventDefault();ev.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))
 }
});
document.addEventListener('change',ev=>{
 const {id,value}=ev.target;
 if(!['month','focus','rank'].includes(id))return;
 state[id]=id==='rank'?value:+value;
 resetMask();update('#'+id)
});
document.addEventListener('input',ev=>{
 if(ev.target.id!=='capacity')return;
 state.capacity=+ev.target.value;
 // Preserve the dragged input node while refreshing the surrounding numbers.
 const slider=ev.target,old=main.querySelector('.queuegrid'),temp=document.createElement('div');
 temp.innerHTML=queue();
 const result=temp.querySelector('.queuegrid');
 old.querySelector('.big').innerHTML=result.querySelector('.big').innerHTML;
 old.querySelector('label').textContent=result.querySelector('label').textContent;
 old.querySelector('.darkfoot').innerHTML=result.querySelector('.darkfoot').innerHTML;
 old.lastElementChild.replaceWith(result.lastElementChild);
 main.querySelector('.list').replaceWith(temp.querySelector('.list'));
 slider.setAttribute('aria-valuetext',state.capacity+' fundos por mês');
});
render();
