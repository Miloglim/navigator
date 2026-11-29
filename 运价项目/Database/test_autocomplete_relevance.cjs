const assert=require('assert');
const fs=require('fs');
const vm=require('vm');

const html=fs.readFileSync('web/index.html','utf8');
const foldStart=html.indexOf('function foldKey');
const foldEnd=html.indexOf('function buildAliasIndex',foldStart);
const scoreStart=html.indexOf('const AC_MATCH_WEIGHTS');
const scoreEnd=html.indexOf('function acQuery(kind',scoreStart);
assert.ok(foldStart>=0 && foldEnd>foldStart);
assert.ok(scoreStart>=0 && scoreEnd>scoreStart);

const context={AC_MAX:12,Intl};
vm.createContext(context);
vm.runInContext(html.slice(foldStart,foldEnd)+html.slice(scoreStart,scoreEnd),context);

const items=[
  {v:'华南基本港',d:['华南基本港'],a:[],x:['Nansha','Shekou']},
  {v:'广州南沙',d:['广州南沙'],a:['Nansha'],x:[]},
  {v:'Nansha',d:['Nansha','南沙'],a:['NS'],x:[]},
];
assert.deepStrictEqual(Array.from(context.acQueryItems(items,'nansha'),item=>item.v),
                       ['Nansha','广州南沙','华南基本港']);
assert.deepStrictEqual(Array.from(context.acQueryItems(items,'华南'),item=>item.v),['华南基本港']);
assert.equal(context.acItemScore(items[2],'nansha'),100);
assert.equal(context.acItemScore(items[0],'nansha'),50);
console.log('PASS: autocomplete prioritizes direct names over aliases and group members');
