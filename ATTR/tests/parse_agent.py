import io, json, sys, collections
p, out = sys.argv[1], sys.argv[2]
texts=[]; tools=collections.Counter(); last=None
for l in io.open(p,encoding='utf-8'):
    l=l.strip()
    if not l: continue
    try: e=json.loads(l)
    except Exception: continue
    t=e.get('type')
    if t=='tool_call': tools[e.get('tool')]+=1
    if t in ('assistant_message','message','text','final'):
        txt=e.get('text') or (e.get('message') or {}).get('text') if isinstance(e.get('message'),dict) else e.get('text')
        if isinstance(e.get('message'), list):
            txt=''.join(x.get('text','') for x in e['message'] if isinstance(x,dict))
        if txt: last=txt
    # collect any long text field
    if isinstance(e.get('text'), str) and len(e['text'])>50: last=e['text']
io.open(out,'w',encoding='utf-8').write(last or '')
print('tools', dict(tools), 'final chars', len(last or ''))
print((last or '')[:300].replace('\n',' | '))
