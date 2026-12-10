"""Exercise the 8 phases for each point, time range and percentile in offline Chromium."""

from pathlib import Path

from playwright.sync_api import sync_playwright


def verify_page(page):
    tested = 0
    for width in (390, 1280):
        page.set_viewport_size(dict(width=width, height=800))
        tested += page.evaluate("""() => {
        let tested=0;const err=msg=>{throw Error(msg)};
        for(const p of ['439242','440062','445010']) for (const v of ['pristine','before','dry-run','after','repeat','reingest','rollback','rollback-repeat'])
          for(const sc of ['date','run','latest']) for(const pc of ['p75','p90']){
           for(const [k,val] of Object.entries({point:p,phase:v,scope:sc,pct:pc})) document.getElementById(k).value=val;
           document.getElementById('pct').dispatchEvent(new Event('change'));
           const bad=['before','dry-run','rollback','rollback-repeat'].includes(v)
           const cnt=bad?({'439242':34,'440062':1,'445010':2})[p]:0;
           if(!document.getElementById('summary').textContent.includes('有 '+cnt+' 项'))err('wrong fields')
           if(!document.querySelectorAll('svg circle').length)err('empty chart')
           const s=document.getElementById('state').textContent
           if(!s.includes(p))err('wrong id')
           if(sc==='latest'&&!s.includes('已不在此截面'))err('latest')
           if(sc==='date'&&pc==='p90'){
             if(!s.includes(({'439242':'5 个候选，4 点','440062':'17 个候选，6 点','445010':'22 个候选，8 点'})[p]))err('wrong front')
             const rates=({'439242':['17.76%','17.77%'],'440062':['96.58%','95.63%'],'445010':['0.87%','0.86%']})[p];
             const r=document.querySelectorAll('#values tr')[p==='445010'?3:2].querySelectorAll('td');
             if(r[0].textContent!==rates[0]||r[1].textContent!==rates[1]||r[2].textContent!==rates[+bad])err('percentage rounding');
             let first=document.querySelector('#values tr')
             if(p==='439242'){
               if(first.querySelectorAll('.diff').length !== (bad?2:1))err('wrong changes')
               const missing=Array.from(document.querySelectorAll('#values td:last-child')).filter(x=>x.textContent==='字段缺失').length
               if(missing!==(bad?20:0))err('wrong missing fields')
             }
           }
           if(document.documentElement.scrollWidth>innerWidth+1)err('overflow')
           tested++
        }
        return tested
        }""")
    assert tested == 288
    return tested


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            page = b.new_page(offline=True)
            page.goto(Path(__file__).resolve().with_name("explore.html").as_uri())
            print(verify_page(page), "offline cases passed")
        finally:
            b.close()
