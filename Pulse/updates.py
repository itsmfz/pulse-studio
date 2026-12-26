"""Public GitHub Releases feed. Installation requires the embedded publisher key."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

VERSION = '2.1.0-beta.2'
REPO = 'itsmfz/pulse-studio'
API = f'https://api.github.com/repos/{REPO}/releases?per_page=30'
RELEASES = f'https://github.com/{REPO}/releases'
LIMIT = 300 * 1024 * 1024


def version(text):
    m = re.fullmatch(r'v?(\d{1,6})\.(\d{1,6})(?:\.(\d{1,6}))?(?:-beta\.(\d{1,6}))?',text)
    if not m:
        return None
    major,minor,patch,beta=m.groups()
    return int(major),int(minor),int(patch or 0),beta is None,int(beta or 0)


def choose(entries, current=VERSION):
    if not isinstance(entries,list):
        raise ValueError('Unexpected GitHub release response.')
    candidates=[]
    for item in entries:
        tag=item.get('tag_name','')
        v=version(tag)
        if not v or item.get('draft') or v<=version(current):
            continue
        if item.get('prerelease') and v[3] or version(current)[3] and not v[3]:
            continue
        label=tag.removeprefix('v')
        assets={a['name']:a for a in item.get('assets',[]) if a.get('state')=='uploaded'}
        for suffix in ('','-unsigned'):
            name=f'Pulse-Setup-{label}{suffix}.exe'
            if name in assets and name+'.sig' in assets and 0<assets[name]['size']<=LIMIT and assets[name+'.sig']['size']==384:
                candidates.append((v,dict(tag=tag,name=name,size=assets[name]['size'])))
                break
    return max(candidates,key=lambda c:c[0])[1] if candidates else None


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        addr=urlsplit(newurl)
        if addr.scheme!='https' or addr.netloc not in ('github.com','release-assets.githubusercontent.com',
                                                       'objects.githubusercontent.com','api.github.com'):
            raise ValueError('Unexpected GitHub redirect.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def request(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Pulse-Studio/'+VERSION})
    return urllib.request.build_opener(GitHubRedirect()).open(req,timeout=15)


def check():
    with request(API) as response:
        return choose(json.loads(response.read(2*1024*1024)))


def download(url,dest,size,progress):
    with request(url) as response, dest.open('xb') as out:
        received=0
        while True:
            chunk=response.read(512*1024)
            if not chunk:break
            received+=len(chunk)
            if received>size:raise ValueError('Update exceeds the expected size.')
            out.write(chunk)
            progress(int(received*100/size))
        if received!=size:raise ValueError('Update download incomplete. Try again.')


def install(release,progress):
    if not getattr(sys,'frozen',False):
        raise ValueError('Install updates from a packaged copy of Pulse.')
    root=Path(sys.executable).parent
    if shutil.disk_usage(root).free<release['size']*5:
        raise OSError('Free more space on the application drive before updating.')
    stage=Path(tempfile.mkdtemp(prefix='.pulse-update-',dir=root))
    name=release['name']
    url=f"{RELEASES}/download/{release['tag']}/{name}"
    helper=stage/'PulseUpdate.exe'
    proc=None
    try:
        download(url+'.sig',stage/(name+'.sig'),384,lambda _:None)
        download(url,stage/name,release['size'],progress)
        shutil.copyfile(root/'_internal'/'PulseUpdate.exe',helper)
        proc=subprocess.Popen([str(helper),name,str(os.getpid())],cwd=stage,creationflags=subprocess.CREATE_NO_WINDOW)
        while not (stage/'ready').exists():
            if proc.poll() is not None:
                error=stage/'error.txt'
                raise OSError(error.read_text(encoding='utf-8-sig') if error.exists() else 'Unable to verify update.')
            time.sleep(.2)
        return True
    except Exception:
        if proc is None or proc.poll() is not None:
            shutil.rmtree(stage,ignore_errors=True)
        raise
