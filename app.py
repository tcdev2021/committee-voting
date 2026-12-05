import hashlib, hmac, secrets, csv, io
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import requests
import streamlit as st

TITLE='Bangladesh Sanatan Sanskritic Parishad, Stavanger — Executive Committee Election 2027'
TZ=ZoneInfo('Europe/Oslo')
st.set_page_config(page_title='Executive Committee Election 2027')
url=st.secrets['SUPABASE_URL'].rstrip('/')+'/rest/v1/'
headers={'apikey':st.secrets['SUPABASE_KEY']}
NORMS='''**1. Voting Eligibility:** Each eligible participant, including nominated candidates, may cast only one ballot.

**2. Unique Voting Identity Number (Voting ID):** Each participant shall receive a unique, confidential Voting ID that can be used only once. Participants must keep it private and use it carefully. Sharing is strictly prohibited, and no replacement or additional Voting ID shall be issued.

**3. Voting Confidentiality:** Voting choices shall not be linked to individual voter identities in the application's ballot records.

**4. Candidate Selection:** Each voter must select exactly four different candidates — two males and two females. No other combination is permitted.

**5. Point Allocation:** President preference: 5 points; Vice President preference: 3 points; Executive Member preference: 2 points each. Each ballot carries a total of 12 points.

**6. Self-Voting:** Nominated candidates are permitted to vote for themselves.

**7. Candidate Ranking:** All candidates shall be ranked according to their total accumulated points.

**8. Committee Composition:** The two highest-scoring male candidates and two highest-scoring female candidates shall form the new Executive Committee, subject to Point 10.

**9. Position Allocation:** Among the four selected candidates, the highest scorer shall become President, the second-highest Vice President, and the remaining two Executive Members, subject to Point 10.

**10. Tie Resolution and Election-Related Issues:** In the event of a tie or any other voting or election-related issue, the current Executive Committee shall have the authority to finalize the elected positions or adopt the most appropriate, fair, and transparent approach to resolve the matter.

**11. Voting Deadline:** Voting shall automatically close at the announced deadline. Participants must vote within the allotted time. No extensions, late votes, or alternative voting arrangements shall be permitted.

**12. Result Publication:** Election results shall remain private to the administrator until officially published.

**13. Final Submission:** Once submitted, a vote cannot be changed, withdrawn, or resubmitted.

**14. Acceptance of Norms:** All participants must read, understand, and agree to these guidelines before submitting their votes.

*All participants are requested to maintain fairness, mutual respect, confidentiality, and the democratic spirit of the election.*'''
def api(path,method='GET',**kwargs):
    r=requests.request(method,url+path,headers=headers,timeout=20,**kwargs); r.raise_for_status(); return r.json() if r.content else None
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def patch(x): api('election?id=eq.1','PATCH',json=x)
def parse(x): return datetime.fromisoformat(x.replace('Z','+00:00')) if x else None
def results(candidates):
    rows=api('ballots?select=candidate,points'); counts={i:{2:0,3:0,5:0} for i in candidates}
    for r in rows: counts[r['candidate']][r['points']]+=1
    out=[{'Candidate':candidates[i]['name'],'Gender':candidates[i]['gender'],'5-point votes':v[5],'3-point votes':v[3],'2-point votes':v[2],'Total points':sum(k*n for k,n in v.items())} for i,v in counts.items()]
    out.sort(key=lambda x:-x['Total points'])
    for x in out: x['Rank']=1+sum(y['Total points']>x['Total points'] for y in out)
    return out,len(rows)//4

def proposed(scores,n):
    if not n: return None,'No ballots yet.'
    selected=[]
    for gender in ['Male','Female']:
        group=[x for x in scores if x['Gender']==gender]
        if len(group)<2: return None,'Candidate gender information is incomplete.'
        if len(group)>2 and group[1]['Total points']==group[2]['Total points']: return None,'Tie at a gender selection boundary; committee decision required.'
        selected+=group[:2]
    selected.sort(key=lambda x:-x['Total points'])
    if any(selected[i]['Total points']==selected[i+1]['Total points'] for i in [0,1]): return None,'Tie affecting office allocation; committee decision required.'
    return [{'Position':p,'Candidate':x['Candidate'],'Gender':x['Gender'],'Total points':x['Total points']} for p,x in zip(['President','Vice President','Executive Member','Executive Member'],selected)],'Provisional selection — subject to current Executive Committee approval under Point 10.'
def show_scores(scores,n):
    st.dataframe(scores,hide_index=True); st.caption(f'Votes cast: {n}. See Point 10 for tie resolution and other election issues.')
    p,msg=proposed(scores,n); st.info(msg)
    if p: st.dataframe(p,hide_index=True)
def download(data,name):
    if data:
        buf=io.StringIO(); fields=list(dict.fromkeys(k for x in data for k in x)); w=csv.DictWriter(buf,fieldnames=fields); w.writeheader(); w.writerows(data); st.download_button('Download CSV',buf.getvalue(),name,'text/csv',key=name)
def local_dt(d,t):
    naive=datetime.combine(d,t); a=naive.replace(tzinfo=TZ,fold=0); b=naive.replace(tzinfo=TZ,fold=1)
    if a.utcoffset()!=b.utcoffset(): raise ValueError('Ambiguous or nonexistent local time; choose another time.')
    return a
try:
    e=api('election?id=eq.1&select=*')[0]; cs={c['id']:c for c in api('candidates?select=id,name,gender&order=id')}
    start,end=parse(e['starts_at']),parse(e['ends_at']); now=datetime.now(timezone.utc)
    expired=bool(end and now>=end); active=bool(not e['closed'] and start and end and start<=now<end)
    st.title('Bangladesh Sanatan Sanskritic Parishad, Stavanger'); st.header('Executive Committee Election 2027')
    mode=st.sidebar.radio('View',['Voting','Administrator'])
    if mode=='Administrator':
        if not st.session_state.get('admin'):
            with st.form('login',clear_on_submit=True):
                pw=st.text_input('Administrator password',type='password'); login=st.form_submit_button('Sign in')
            if login:
                if hmac.compare_digest(pw.encode(),str(st.secrets['ADMIN_PASSWORD']).encode()): st.session_state.admin=True; st.rerun()
                else: st.error('Incorrect password')
            st.stop()
        if st.sidebar.button('Sign out'):
            st.session_state.pop('admin',None); st.session_state.pop('new_codes',None); st.rerun()
        if expired and not e['closed']: patch({'closed':True}); st.rerun()
        st.subheader('Administrator dashboard'); st.write('Voting open' if active else 'Voting closed' if e['closed'] else 'Voting scheduled'); st.write('Results published' if e['published'] else 'Results private')
        scores,n=results(cs); remaining=len(api('credentials?select=digest'))
        a,b,c=st.columns(3); a.metric('Eligible voters',e['eligible_voters']); b.metric('Votes cast',n); c.metric('Unused IDs',remaining)
        st.metric('Total points',sum(x['Total points'] for x in scores)); st.progress(min(1,n/max(1,e['eligible_voters']))); st.button('Refresh scores'); show_scores(scores,n)
        download([{'Election':e['title'],'Eligible voters':e['eligible_voters'],'Votes cast':n,**x} for x in scores],'election-results.csv')
        if start and end: st.write(f'Schedule (Norway): {start.astimezone(TZ):%Y-%m-%d %H:%M} – {end.astimezone(TZ):%Y-%m-%d %H:%M}')
        if not e['closed']:
            if st.button('Close voting now'): patch({'closed':True}); st.rerun()
        else:
            if n==0 and remaining==0 and not start and not e['published']:
                st.subheader('Candidate Management')
                st.caption(f'Total candidates: {len(cs)}')
                st.dataframe(list(cs.values()), hide_index=True)
                action=st.radio('Action',['Add candidate','Edit candidate','Delete candidate'],horizontal=True)
                target=None
                if action!='Add candidate' and cs:
                    target=st.selectbox('Select candidate',list(cs),format_func=lambda i:f"{cs[i]['name']} (ID {i})")
                if action=='Add candidate' or target is not None:
                    old=cs.get(target,{})
                    with st.form('candidate_action_'+action):
                        if action=='Delete candidate':
                            st.warning(f"Remove {old['name']}?")
                            confirmed=st.checkbox('Confirm deletion')
                            name=gender=None
                        else:
                            name=st.text_input('Candidate name',old.get('name','')).strip()
                            gender=st.selectbox('Gender',['Male','Female'],index=['Male','Female'].index(old['gender']) if old.get('gender') in ['Male','Female'] else None)
                            confirmed=True
                        save=st.form_submit_button(action)
                    if save:
                        if not confirmed: st.error('Confirm deletion first.')
                        elif action!='Delete candidate' and (not name or not gender): st.error('Enter name and gender.')
                        elif action!='Delete candidate' and any(c['name'].casefold()==name.casefold() for i,c in cs.items() if i!=target): st.error('Candidate name already exists. Use a distinct name.')
                        else:
                            r=api('rpc/manage_candidate','POST',json={'p_action':action.split()[0].lower(),'p_id':target,'p_name':name,'p_gender':gender})
                            st.session_state.notice=r; st.rerun()
                else: st.info('No candidates to edit or delete.')
                if all(c['gender'] in ['Male','Female'] for c in cs.values()) and all(sum(c['gender']==g for c in cs.values())>=2 for g in ['Male','Female']):
                    if st.button('Generate 20 unique Voting IDs'):
                        codes=[str(secrets.randbelow(10**24)).zfill(24) for _ in range(20)]
                        api('credentials','POST',json=[{'digest':digest(x)} for x in codes]); st.session_state.new_codes=codes; st.rerun()
            if st.session_state.get('new_codes'):
                st.warning('Download and securely distribute these IDs now. They cannot be recovered from the database.'); st.download_button('Download private Voting IDs','\n'.join(st.session_state.new_codes),'private-voting-ids.txt')
            if n==0 and remaining==e['eligible_voters'] and not start and not e['published'] and all(c['gender'] in ['Male','Female'] for c in cs.values()) and all(sum(c['gender']==g for c in cs.values())>=2 for g in ['Male','Female']):
                t=datetime.now(TZ)+timedelta(minutes=5); u=t+timedelta(hours=1)
                with st.form('schedule'):
                    sd=st.date_input('Start date',t.date()); stime=st.time_input('Start time (Norway)',t.time()); ed=st.date_input('End date',u.date()); etime=st.time_input('End time (Norway)',u.time()); arm=st.form_submit_button('Confirm schedule and enable voting')
                if arm:
                    s,f=local_dt(sd,stime),local_dt(ed,etime)
                    if f<=s or f<=datetime.now(TZ): st.error('End must be after start and in the future.')
                    else: patch({'starts_at':s.isoformat(),'ends_at':f.isoformat(),'closed':False}); st.rerun()
            if n and not e['published'] and st.button('Publish results'): patch({'published':True}); st.rerun()
            if n and st.button('Save final results to archive'):
                api('election_archive','POST',json={'title':e['title'],'eligible_voters':e['eligible_voters'],'votes_cast':n,'total_points':sum(x['Total points'] for x in scores),'results':scores}); st.success('Archive saved')
            with st.expander('Reset election — destructive'):
                st.warning('Clears ballots, IDs and schedule. Existing results are archived. Do not use during the real election.')
                confirm=st.text_input('Type RESET ELECTION')
                if st.button('Reset election',disabled=confirm!='RESET ELECTION'):
                    r=api('rpc/reset_election','POST',json={'p_confirmation':confirm}); st.session_state.pop('new_codes',None); st.session_state.notice=r; st.rerun()
            if st.session_state.get('notice'): st.info(st.session_state.pop('notice'))
        with st.expander('Saved election archives'):
            for a in api('election_archive?select=*&order=id.desc'):
                st.write(a['title'],a['archived_at']); download(a['results'],f"archive-{a['id']}.csv")
    else:
        with st.expander('Voting Norms and Guidelines',expanded=True): st.markdown(NORMS)
        if start and end:
            st.write(f'Voting period (Norway): {start.astimezone(TZ):%Y-%m-%d %H:%M} – {end.astimezone(TZ):%Y-%m-%d %H:%M}')
        if not active:
            st.info('Voting has not started.' if not e['closed'] and start and now<start else 'Voting is closed.')
            if e['published'] and (e['closed'] or expired): scores,n=results(cs); st.subheader('Published results'); show_scores(scores,n)
            else: st.caption('Results have not been published.')
        else:
            def countdown():
                seconds=max(0,int((end-datetime.now(timezone.utc)).total_seconds())); h,r=divmod(seconds,3600); m,s=divmod(r,60); st.metric('Time remaining',f'{h:02d}:{m:02d}:{s:02d}');
                if seconds==0: st.caption('Deadline reached. Refresh to see closed status.')
            if hasattr(st,'fragment'): st.fragment(run_every='1s')(countdown)()
            else: countdown(); st.button('Refresh countdown')
            st.warning('Keep your Voting ID private. It works only once and cannot be replaced. Your submitted vote is final.')
            if st.session_state.get('voted'): st.success('Your vote has been submitted successfully.')
            else:
                code=st.text_input('Unique Voting Identity Number (Voting ID)',type='password')
                choices=[st.selectbox(role,list(cs),index=None,format_func=lambda i:f"{cs[i]['name']} ({cs[i]['gender']})",key=f'vote{j}') for j,role in enumerate(['President preference (5 points)','Vice President preference (3 points)','Executive Member preference 1 (2 points)','Executive Member preference 2 (2 points)'])]
                valid=None not in choices and len(set(choices))==4 and sum(cs[i]['gender']=='Male' for i in choices)==2 and sum(cs[i]['gender']=='Female' for i in choices)==2
                if None not in choices and not valid: st.error('Select four distinct candidates: exactly two males and two females.')
                accept=st.checkbox('I have read, understood and agreed to the Voting Norms and Guidelines. I have reviewed my selections and understand that my vote is final.')
                if st.button('Submit anonymous ballot',disabled=not (valid and accept and code.strip() and datetime.now(timezone.utc)<end)):
                    r=api('rpc/submit_vote','POST',json=dict(zip(['p_digest','p_president','p_vice_president','p_member1','p_member2'],[digest(code.strip()),*choices])))
                    if r=='Vote submitted successfully': st.session_state.voted=True; st.rerun()
                    else: st.error(r)
except (requests.RequestException,KeyError,IndexError,ValueError) as exc:
    st.error('Unable to complete or confirm the operation. Contact the organizer before retrying.')
    if st.session_state.get('admin') and isinstance(exc, requests.HTTPError) and exc.response is not None:
        response = exc.response
        try:
            error_code = str(response.json().get('code', 'unknown'))
        except (ValueError, AttributeError):
            error_code = 'unknown'
        st.warning(f'Administrator diagnostic: HTTP {response.status_code}; database error code: {error_code}')
        # Show server error text only for the reset RPC, never request headers or body.
        if response.request is not None and response.request.url.split('?')[0].endswith('/rpc/reset_election'):
            try:
                payload = response.json()
                for field in ('message', 'details', 'hint'):
                    value = payload.get(field)
                    if isinstance(value, str) and value:
                        for key in ('SUPABASE_KEY', 'ADMIN_PASSWORD'):
                            secret = str(st.secrets[key])
                            if secret:
                                value = value.replace(secret, '[redacted]')
                        st.text(f'{field}: {value[:2000]}')
            except (ValueError, AttributeError):
                pass

    elif st.session_state.get('admin'):
        st.warning(f'Administrator diagnostic: {type(exc).__name__}')