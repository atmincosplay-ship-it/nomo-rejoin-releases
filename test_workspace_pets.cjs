// Run from the repository root with Playwright and Chromium installed.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium'});
  try {
    const p=await browser.newPage();
    await p.route('**/*',r=>r.request().url()==='http://localhost/'
      ? r.fulfill({path:'GAG_Workspace_V9_26.html',contentType:'text/html'}) : r.abort());
    await p.goto('http://localhost/');
    const result=await p.evaluate(()=>{
      const premium='Festive Winter Stag', ordinary='Winter Stag';
      const data={sell_pets:{'Festive Premium Glacier Egg':{[premium]:true},
        'Glacier Egg':{[ordinary]:true}}};
      applyGiftBaseData(data);
      renderGiftPets();
      const initial=[getPetMode(premium),getPetMode(ordinary),getMarketPets(),getHatchingPets()];
      setPetMode(ordinary,'hatch');
      setPetMode(premium,'market');
      data.sell_pets['Glacier Egg'][ordinary]=false;
      applyGiftBaseData(data);
      flushSaves(false);
      return [initial,getMarketPets(),getHatchingPets()];
    });
    assert.deepEqual(result,[['ignore','hatch',[],['Winter Stag']],['Festive Winter Stag'],['Winter Stag']]);
    await p.reload();
    assert.deepEqual(await p.evaluate(()=>[getMarketPets(),getHatchingPets()]),result.slice(1));
    assert.deepEqual(await p.evaluate(()=>{
      document.getElementById('sellImportMode').value='market';
      applyGiftBaseData({sell_pets:{
        'Rainbow Premium Autumn Egg':{'Rainbow Enfield':false},
        'Rainbow Campfire Egg':{'Rainbow Newt':true},
        'Premium Primal Egg':{'Premium Dino':false},
        'Autumn Egg':{Enfield:false}, 'Campfire Egg':{Newt:true},
        'Primal Egg':{Dino:false}, 'Rainbow Solo Egg':{Solo:true}
      }});
      return ['Rainbow Enfield','Rainbow Newt','Premium Dino','Enfield','Newt','Dino','Solo'].map(getPetMode);
    }),['ignore','ignore','ignore','market','hatch','market','hatch']);
    assert.deepEqual(await p.evaluate(()=>{
      giftState.newPets=['old import','old paste'];
      giftState.petModes={'old paste':'hatch'};
      return ['old import','old paste','already reviewed'].map(getPetMode);
    }),['ignore','ignore','hatch']);
  } finally {await browser.close()}
})();
