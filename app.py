import hashlib
import requests
import streamlit as st

st.set_page_config(page_title='Executive Committee Election')
st.title('Executive Committee Election')
url = st.secrets['SUPABASE_URL'].rstrip('/') + '/rest/v1/'
headers = {'apikey': st.secrets['SUPABASE_KEY']}

def api(path, method='GET', **kwargs):
    r = requests.request(method, url + path, headers=headers, timeout=20, **kwargs)
    r.raise_for_status()
    return r.json()

try:
    candidates = api('candidates?select=id,name&order=id')
    closed = api('election?id=eq.1&select=closed')[0]['closed']
    names = {c['id']: c['name'] for c in candidates}
    if closed:
        st.info('Voting is closed.')
        rows = api('ballots?select=candidate,points')
        if rows:
            totals = dict.fromkeys(names, 0)
            for row in rows:
                totals[row['candidate']] += row['points']
            st.subheader('Final results')
            st.table([{'Candidate': names[i], 'Points': totals[i]} for i in sorted(names, key=lambda i: (-totals[i], names[i]))])
            st.caption(f'Ballots: {len(rows)//4} | Total points: {sum(totals.values())}. Ties require an agreed rule.')
    else:
        st.caption('Select four different candidates. Each code works once.')
        with st.form('ballot'):
            code = st.text_input('Private voting code', type='password')
            choices = [st.selectbox(role, list(names), index=None, format_func=lambda i: names[i], key=str(j)) for j, role in enumerate(['President (5 points)', 'Vice President (3 points)', 'Executive Member 1 (2 points)', 'Executive Member 2 (2 points)'])]
            submitted = st.form_submit_button('Submit anonymous ballot')
        if submitted:
            if not code.strip() or None in choices or len(set(choices)) != 4:
                st.error('Enter your code and select four different candidates.')
            else:
                result = api('rpc/submit_vote', 'POST', json=dict(zip(['p_digest','p_president','p_vice_president','p_member1','p_member2'], [hashlib.sha256(code.strip().encode()).hexdigest(), *choices])))
                if result == 'Vote submitted successfully':
                    st.success(result)
                else:
                    st.error(result)
except (requests.RequestException, KeyError, IndexError, ValueError):
    st.error('Unable to connect or confirm the submission. Contact the organizer before retrying.')
