import sys, subprocess, os
src, out, h = sys.argv[1], sys.argv[2], sys.argv[3]
doc = open(src).read()
if 'zoom' not in doc: doc = doc.replace('<html dir="rtl"', '<html style="zoom:2" dir="rtl"', 1)
tmp = src.replace('.html','_2x.html'); open(tmp,'w').write(doc)
subprocess.run(['google-chrome','--headless=new','--disable-gpu','--no-sandbox','--hide-scrollbars',
  '--window-size=2160,%s'%h,'--screenshot='+out,tmp], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print('rendered', out, os.path.getsize(out) if os.path.exists(out) else 'MISSING')
