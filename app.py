import hashlib
import hmac
import secrets
import csv
import io
import requests
import streamlit as st

st.set_page_config(page_title='Executive Committee Election')
url = st.secrets['SUPABASE_URL'].rstrip('/') + '/rest/v1/'
headers = {'apikey': st.secrets['SUPABASE_KEY']}

def api(path, method='GET', **kwargs):
    r = requests.request(method, url + path, headers=headers, timeout=20, **kwargs)
    r.raise_for_status()
    return r.json() if r.content else None

def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()

def results(names):
    rows = api('ballots?select=candidate,points')
    counts = {i: {2:0,3:0,5:0} for i in names}
    for row in rows:
        counts[row['candidate']][row['points']] += 1
    out = [{'Candidate':names[i], '5-point votes':v[5], '3-point votes':v[3], '2-point votes':v[2], 'Total points':sum(k*n for k,n in v.items())} for i,v in counts.items()]
    out.sort(key=lambda x:-x['Total points'])
    for x in out:
        x['Rank'] = 1+sum(y['Total points']>x['Total points'] for y in out)
    return out, len(rows)//4

def download(data, name):
    if data:
        buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
        st.download_button('Download CSV',buf.getvalue(),name,'text/csv',key=name)

def patch(values):
    api('election?id=eq.1','PATCH',json=values)

try:
    election=api('election?id=eq.1&select=*')[0]
    names={c['id']:c['name'] for c in api('candidates?select=id,name&order=id')}
    st.title(election['title'])
    mode=st.sidebar.radio('View',['Voting','Administrator'])
    if mode=='Administrator':
        if not st.session_state.get('admin'):
            with st.form('login',clear_on_submit=True):
                password=st.text_input('Administrator password',type='password')
                login=st.form_submit_button('Sign in')
            if login:
                if hmac.compare_digest(password.encode(),str(st.secrets['ADMIN_PASSWORD']).encode()):
                    st.session_state.admin=True; st.rerun()
                else: st.error('Incorrect password')
            st.stop()
        if st.sidebar.button('Sign out'):
            st.session_state.admin=False; st.session_state.pop('new_codes',None); st.rerun()
        st.subheader('Administrator dashboard')
        scores,n=results(names)
        remaining=len(api('credentials?select=digest'))
        st.write('Voting closed' if election['closed'] else 'Voting open')
        st.write('Results published' if election['published'] else 'Results private')
        a,b,c=st.columns(3); a.metric('Eligible voters',election['eligible_voters']); b.metric('Votes cast',n); c.metric('Unused codes',remaining)
        st.metric('Total points',sum(x['Total points'] for x in scores))
        st.progress(min(1,n/max(1,election['eligible_voters'])))
        st.button('Refresh scores')
        st.dataframe(scores,hide_index=True)
        st.caption('Equal totals share a rank. Resolve ties using agreed rules before assigning offices.')
        download([{'Election':election['title'],'Eligible voters':election['eligible_voters'],'Votes cast':n,**x} for x in scores],'election-results.csv')
        if not election['closed']:
            if st.button('Close voting'): patch({'closed':True}); st.rerun()
        else:
            if not election['published'] and n+remaining==election['eligible_voters'] and remaining and st.button('Open voting'):
                patch({'closed':False}); st.rerun()
            if n and not election['published'] and st.button('Publish results'):
                patch({'published':True}); st.rerun()
            if n and st.button('Save final results to archive'):
                api('election_archive','POST',json={'title':election['title'],'eligible_voters':election['eligible_voters'],'votes_cast':n,'total_points':sum(x['Total points'] for x in scores),'results':scores}); st.success('Archive saved')
            if n==0 and remaining==0:
                with st.form('names'):
                    title=st.text_input('Election title',election['title'])
                    edited={i:st.text_input(f'Candidate {i}',name,key=f'name{i}') for i,name in names.items()}
                    save=st.form_submit_button('Save candidate names')
                if save:
                    if not title.strip() or any(not x.strip() for x in edited.values()) or len({x.strip().casefold() for x in edited.values()})!=len(names): st.error('Enter distinct nonempty names and title.')
                    else:
                        for i,name in edited.items(): api(f'candidates?id=eq.{i}','PATCH',json={'name':name.strip()})
                        patch({'title':title.strip()}); st.rerun()
                if st.button('Generate 20 voting codes'):
                    codes=[secrets.token_urlsafe(24) for _ in range(20)]
                    api('credentials','POST',json=[{'digest':digest(x)} for x in codes]); st.session_state.new_codes=codes; st.rerun()
            if st.session_state.get('new_codes'):
                st.warning('Save these private codes now. They cannot be recovered from the database.')
                st.download_button('Download private voting codes','\n'.join(st.session_state.new_codes),'private-voting-codes.txt')
        with st.expander('Saved election archives'):
            archives=api('election_archive?select=*&order=id.desc')
            for archive in archives:
                st.write(archive['title'],archive['archived_at']); download(archive['results'],f"archive-{archive['id']}.csv")
        st.caption('Reset is intentionally not enabled yet; it requires a separate safe database operation.')
    elif election['closed']:
        st.info('Voting is closed.')
        if election['published']:
            scores,n=results(names); st.subheader('Published results'); st.dataframe(scores,hide_index=True); st.caption(f'Votes cast: {n}. Equal totals require tie resolution.')
        else: st.caption('Results have not been published.')
    else:
        st.caption('Select four different candidates. Each code works once.')
        with st.form('ballot',clear_on_submit=True):
            code=st.text_input('Private voting code',type='password')
            choices=[st.selectbox(role,list(names),index=None,format_func=lambda i:names[i],key=f'vote{j}') for j,role in enumerate(['President (5 points)','Vice President (3 points)','Executive Member 1 (2 points)','Executive Member 2 (2 points)'])]
            submitted=st.form_submit_button('Submit anonymous ballot')
        if submitted:
            if not code.strip() or None in choices or len(set(choices))!=4: st.error('Enter your code and select four different candidates.')
            else:
                result=api('rpc/submit_vote','POST',json=dict(zip(['p_digest','p_president','p_vice_president','p_member1','p_member2'],[digest(code.strip()),*choices])))
                if result=='Vote submitted successfully': st.success(result)
                else: st.error(result)
except (requests.RequestException,KeyError,IndexError,ValueError):
    st.error('Unable to connect or confirm the operation. Contact the organizer before retrying.')
