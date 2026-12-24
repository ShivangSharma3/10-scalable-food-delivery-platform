const el = id => document.getElementById(id);
const money = n => '₹'+n.toLocaleString('en-IN');
let menu, state, kitchen=-1, busy=false, timer, socket;
function node(tag,text='',style=''){
  const e=document.createElement(tag);
  e.textContent=text;
  e.className=style;
  return e;
}
function button(label,action,style=''){
  const b=node('button',label,style);
  b.onclick=action;
  return b;
}
function toast(text){
  clearTimeout(timer);
  el('toast').textContent=text;
  el('toast').hidden=false;
  timer=setTimeout(()=>el('toast').hidden=true,4500);
}
async function api(path,method='GET',data,key){
  const headers={'Content-Type':'application/json'};
  if(key)headers['Idempotency-Key']=key;
  const response=await fetch('/api/'+path,{method,headers,body:JSON.stringify(data),cache:'no-store'});
  const result=await response.json();
  if(!response.ok)throw Error(result.detail || 'Please try again.');
  return result;
}
function page(orders){
  el('menu').hidden=orders;
  el('orders').hidden=!orders;
  el('browse').classList.toggle('chosen',!orders);
  el('history').classList.toggle('chosen',orders);
  window.scrollTo(0,0);
}
function setState(next){
  if(state && next.revision<state.revision)return;
  const changed=!state || state.revision!==next.revision;
  state=next;
  if(changed){drawMenu();drawCart();}
  drawOrders();
}
async function mutate(fn){
  if(busy)return;
  busy=true;
  try{await fn();}
  catch(error){
    toast(error.message);
    try{setState(await api('account'));}catch{}
  }finally{busy=false;}
}
function change(item,quantity){
  mutate(async()=>setState(await api('cart','PUT',{item,quantity,revision:state.revision})));
}
function controls(dish){
  const count=state.items[dish.id]||0;
  if(!count)return button('Add +',()=>change(dish.id,1),'add');
  const group=node('div','','stepper');
  const remove=button('−',()=>change(dish.id,count-1));
  const add=button('+',()=>change(dish.id,count+1));
  add.disabled=count>=10;
  remove.setAttribute('aria-label','Remove one '+dish.name);
  add.setAttribute('aria-label','Add one '+dish.name);
  group.append(remove,node('b',count),add);
  return group;
}
function drawMenu(){
  const grid=el('dishes');
  grid.replaceChildren();
  const term=el('search').value.trim().toLowerCase();
  for(const dish of menu.dishes){
    const r=menu.restaurants[dish.restaurant];
    if(kitchen!==-1 && kitchen!==dish.restaurant)continue;
    if(el('veg').checked&&!dish.veg)continue;
    if(![dish.name,dish.description,r.name,r.cuisine].join(' ').toLowerCase().includes(term))continue;
    const card=node('article','','dish');
    const photo=node('div','','photo');
    photo.style.setProperty('--x',[0,50,100][dish.id%3]+'%');
    photo.style.setProperty('--y',[3,50,97][dish.restaurant]+'%');
    if(dish.veg)photo.append(node('span','Veg'));
    const row=node('div','','row');
    row.append(node('b',money(dish.price)),controls(dish));
    card.append(photo,node('div',r.name+' · '+r.cuisine,'kitchen'),node('h3',dish.name),
      node('p',dish.description),row);
    grid.append(card);
  }
  el('empty').hidden=grid.children.length>0;
}
function drawCart(){
  const entries=Object.entries(state.items);
  const count=Object.values(state.items).reduce((a,b)=>a+b,0);
  el('bag').textContent='Bag · '+count;
  el('count').textContent=count?count+' items':'';
  const lines=el('lines');
  lines.replaceChildren();
  el('totals').hidden=!count;
  if(!count){
    lines.append(node('p','Your bag is empty. Add a dish to get started.','placeholder'));
    return;
  }
  const restaurant=menu.dishes[entries[0][0]].restaurant;
  lines.append(node('b',menu.restaurants[restaurant].name));
  let subtotal=0;
  for(const [id,quantity] of entries){
    const dish=menu.dishes[id];
    const row=node('div','','row');
    const label=node('div',dish.name);
    label.append(node('p',money(dish.price*quantity)));
    row.append(label,controls(dish));
    lines.append(row);
    subtotal+=quantity*dish.price;
  }
  const fee=menu.fees[restaurant][el('zone').value];
  el('subtotal').textContent=money(subtotal);
  el('fee').textContent=money(fee);
  el('total').textContent=money(fee+subtotal);
}
function drawOrders(){
  const list=el('orderList');
  list.replaceChildren();
  if(!state.orders.length)list.append(node('p','Your orders will appear here after checkout.'));
  for(const order of state.orders){
    const card=node('article','','order');
    const row=node('div','','row');
    const r=menu.restaurants[order.restaurant];
    row.append(node('h2',r.name+' · '+money(order.total)),node('span',order.state,'status'));
    card.append(row,node('p','#'+order.id.slice(0,8)+' · '+new Date(order.created*1000).toLocaleString()),
      node('div',order.items.map(item=>item.quantity+' × '+item.name).join(', ')),
      node('p','Payment: '+order.payment+' · Delivery fee '+money(order.fee)+' · '+menu.zones[order.zone]));
    if(order.courier){
      const route=node('div','','route');
      const track=node('div','','track');
      track.dataset.start=order.changed;
      track.dataset.done=order.state==='delivered'?'yes':'no';
      route.append(node('b',r.area),track,node('b',menu.zones[order.zone]));
      card.append(route,node('p','Courier: '+order.courier+' · Simulated route'));
    }
    const timeline=node('ol');
    for(const event of order.events){
      const li=node('li');
      li.append(node('time',new Date(event.created*1000).toLocaleTimeString()),event.message);
      timeline.append(li);
    }
    card.append(timeline);
    if(['placed','paid','preparing','ready'].includes(order.state)){
      card.append(button('Cancel order',()=>mutate(async()=>{
        if(!confirm('Cancel this simulated order?'))return;
        await api('orders/'+order.id,'DELETE');
        setState(await api('account'));
      })));
    }
    list.append(card);
  }
  progress();
}
function progress(){
  for(const track of document.querySelectorAll('.track')){
    const value=track.dataset.done==='yes'?100:Math.min(98,Math.max(0,(Date.now()/1000-track.dataset.start)*50/state.step));
    track.style.setProperty('--progress',value+'%');
  }
}
function connect(){
  socket=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/live');
  socket.onopen=()=>el('connection').textContent='● Live';
  socket.onmessage=event=>setState(JSON.parse(event.data));
  socket.onclose=()=>{
    el('connection').textContent='Reconnecting…';
    setTimeout(connect,2000);
  };
}
async function init(){
  menu=await api('session');
  menu.zones.forEach((zone,index)=>el('zone').add(new Option(zone,index)));
  menu.restaurants.forEach(r=>el('filters').append(node('button',r.name)));
  setState(await api('account'));
  el('zone').onchange=drawCart;
  el('veg').onchange=el('search').oninput=drawMenu;
  [...el('filters').children].forEach((b,i)=>b.onclick=()=>{
    kitchen=i-1;
    for(const k of el('filters').children)k.classList.toggle('chosen',b===k);
    el('heading').textContent=kitchen<0?'On the menu':menu.restaurants[kitchen].name;
    drawMenu();
  });
  el('browse').onclick=()=>page(false);
  el('history').onclick=()=>page(true);
  el('bag').onclick=()=>{page(false);el('cart').scrollIntoView({behavior:'smooth'});};
  el('checkout').onclick=()=>mutate(async()=>{
    const data={zone:Number(el('zone').value),scenario:el('scenario').value,revision:state.revision};
    const token=crypto.randomUUID();
    const submit=()=>api('orders','POST',data,token);
    try{await submit();}catch(error){if(error instanceof TypeError)await submit();else throw error;}
    setState(await api('account'));
    page(true);
  });
  connect();
  setInterval(progress,500);
}
init().catch(error=>toast(error.message));
