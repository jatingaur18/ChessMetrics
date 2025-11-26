import os
import json
import re
from collections import defaultdict, Counter
from datetime import datetime
from pymongo import MongoClient
from bson import ObjectId
from dotenv import load_dotenv

load_dotenv()
connection_string = os.getenv("mongo_url")
if not connection_string:
    raise RuntimeError("Please set mongo_url in .env")

USERNAME = "jughead_iv"   
QUERY = {"time_class": "rapid"}  

def convert_objectid(o):
    if isinstance(o, ObjectId):
        return str(o)
    raise TypeError(f"Type {type(o)} not serializable")

def safe_lower(s):
    return s.lower() if isinstance(s, str) else s

def parse_pgn_header(pgn, key):
    
    if not isinstance(pgn, str):
        return None
    m = re.search(r'^\[' + re.escape(key) + r'\s+"([^"]+)"\]', pgn, flags=re.MULTILINE)
    if m:
        return m.group(1)
    return None

def normalize_result_type(result_str):
    """Normalize result type strings to consistent categories"""
    if not result_str:
        return 'unknown'
    
    result_lower = result_str.lower()
    
    
    if result_lower in ('resigned', 'resignation'):
        return 'resignation'
    elif result_lower in ('timeout', 'time_forfeit', 'abandoned'):
        return 'timeout'
    elif result_lower in ('checkmated', 'checkmate'):
        return 'checkmate'
    elif result_lower in ('repetition', 'stalemate', 'agreed', 'insufficient material', 
                         'time vs insufficient material', '50 move rule'):
        return result_lower
    elif result_lower in ('win', 'won'):
        return 'unknown'  
    elif result_lower in ('loss', 'lost'):
        return 'unknown'  
    else:
        return result_lower

def extract_win_loss_type(doc, user_color, result_for_user):
    """
    Extract the type of win or loss (resignation, timeout, checkmate, etc.)
    
    Args:
        doc: game document
        user_color: 'white' or 'black' - which color the user played
        result_for_user: 'win' or 'loss' - the result from user's perspective
    
    Returns:
        string describing the type (e.g., 'resignation', 'timeout', 'checkmate')
    """
    white = doc.get('white', {})
    black = doc.get('black', {})
    termination = doc.get('termination', '') or ''
    
    
    opp_color = 'black' if user_color == 'white' else 'white'
    opp = black if user_color == 'white' else white
    
    
    opp_result = opp.get('result', '')
    
    if result_for_user == 'win':
        
        if opp_result:
            win_type = normalize_result_type(opp_result)
            if win_type != 'unknown':
                return win_type
        
        
        
        if 'resignation' in termination.lower() or 'resigned' in termination.lower():
            return 'resignation'
        elif 'timeout' in termination.lower() or 'time' in termination.lower():
            return 'timeout'
        elif 'checkmate' in termination.lower():
            return 'checkmate'
        elif 'abandoned' in termination.lower():
            return 'abandoned'
        else:
            return 'unknown'
    
    elif result_for_user == 'loss':
        
        user = white if user_color == 'white' else black
        user_result = user.get('result', '')
        
        if user_result:
            loss_type = normalize_result_type(user_result)
            if loss_type != 'unknown':
                return loss_type
        
        
        if 'resignation' in termination.lower() or 'resigned' in termination.lower():
            return 'resignation'
        elif 'timeout' in termination.lower() or 'time' in termination.lower():
            return 'timeout'
        elif 'checkmate' in termination.lower():
            return 'checkmate'
        elif 'abandoned' in termination.lower():
            return 'abandoned'
        else:
            return 'unknown'
    
    return 'unknown'

def result_from_game_for_user(doc):
    
    user = USERNAME
    white = doc.get('white', {})
    black = doc.get('black', {})
    
    who_color = None
    if safe_lower(white.get('username','')) == user:
        who_color = 'white'
        res = white.get('result') or doc.get('result')  
    elif safe_lower(black.get('username','')) == user:
        who_color = 'black'
        res = black.get('result') or doc.get('result')
    else:
        return 'unknown', None  

    if not res:
        
        term = doc.get('termination', '') or ''
        if 'draw' in term.lower() or 'stalemate' in term.lower() or 'agreed' in term.lower():
            res = 'draw'
        elif re.search(r'won by', term.lower()):
            
            if safe_lower(term).find(safe_lower(USERNAME)) != -1:
                res = 'win'
            else:
                res = 'loss'
        else:
            res = 'unknown'

    res_low = res.lower()
    if res_low in ('win','won','win/lose','victory'):
        return 'win', who_color
    if res_low in ('loss','lost','resigned','timeout','time_forfeit','abandoned','checkmated'):
        return 'loss', who_color
    if res_low in ('draw','stalemate','agreed','repetition','time vs insufficient material'):
        return 'draw', who_color
    
    if 'resign' in res_low:
        return ('win', who_color) if 'jughead' in safe_lower(doc.get('termination','')) else ('loss', who_color)
    return 'unknown', who_color

def normalize_move_type(mt):
    
    if not mt:
        return 'Unknown'
    mt = mt.strip()
    mapping = {
        'Brilliancy': 'Brilliancy',
        'Best': 'Best',
        'Great': 'Great',
        'Good': 'Good',
        'Inaccuracy': 'Inaccuracy',
        'Mistake': 'Mistake',
        'Blunder': 'Blunder',
        'Book move': 'Book move',
        'Missed Win': 'Missed Win'
    }
    return mapping.get(mt, mt)


client = MongoClient(connection_string)
client.admin.command('ping')
db = client.chess
games_collection = db.games


games_cursor = games_collection.find(QUERY)  
games = list(games_cursor)
print(f"Loaded {len(games)} games from DB for analysis.")


summary = {}
summary['username'] = USERNAME
summary['games_analyzed'] = 0

win_loss_draw = Counter()
win_by_type = Counter()
loss_by_type = Counter()
opponent_bracket = defaultdict(lambda: Counter())  
overall_accuracy_sum = 0.0
overall_accuracy_count = 0
accuracy_per_year = defaultdict(lambda: {'sum':0.0,'count':0})
opening_stats = defaultdict(lambda: Counter())  
opening_followups = defaultdict(lambda: defaultdict(list))  
left_book_stats_user = Counter()  
left_book_stats_opp = Counter()   
phase_move_acc_sum = defaultdict(lambda: {'sum':0.0,'count':0})  
book_moves_total = 0
blunder_positions = []  
movetype_counts = Counter()
movetype_counts_per_year = defaultdict(Counter)


def rating_bracket(r):
    try:
        r = int(r)
    except Exception:
        return 'unknown'
    b = (r // 100) * 100
    return f"{b}-{b+99}"


for doc in games:
    
    white = doc.get('white', {})
    black = doc.get('black', {})
    white_user = safe_lower(white.get('username',''))
    black_user = safe_lower(black.get('username',''))
    if USERNAME not in (white_user, black_user):
        
        continue

    summary['games_analyzed'] += 1
    user_is_white = (white_user == USERNAME)
    user_color = 'white' if user_is_white else 'black'
    opp_color = 'black' if user_is_white else 'white'
    opp = doc.get(opp_color, {})
    opp_rating = opp.get('rating', None)
    bracket = rating_bracket(opp_rating)

    
    res, who_color = result_from_game_for_user(doc)
    win_loss_draw[res] += 1
    opponent_bracket[bracket][res] += 1
    opponent_bracket[bracket]['count'] += 1

    
    if res == 'win':
        win_type = extract_win_loss_type(doc, user_color, 'win')
        win_by_type[win_type] += 1
    elif res == 'loss':
        loss_type = extract_win_loss_type(doc, user_color, 'loss')
        loss_by_type[loss_type] += 1

    

    
    analysis = doc.get('analysis', {}) or {}
    overall_acc = None
    if 'overall_accuracy' in analysis:
        oa = analysis['overall_accuracy']
        
        try:
            overall_acc = oa.get(user_color)
        except Exception:
            overall_acc = None
    
    if overall_acc is None and 'moves' in analysis:
        user_move_accs = [m.get('accuracy') for m in analysis['moves'] if m.get('color') == user_color and isinstance(m.get('accuracy'), (int,float))]
        if user_move_accs:
            overall_acc = sum(user_move_accs)/len(user_move_accs)
    if overall_acc is not None:
        overall_accuracy_sum += overall_acc
        overall_accuracy_count += 1
        
        
        year = None
        
        utcdate = None
        if 'UTCDate' in (doc.get('pgn') or ''):
            utcdate = parse_pgn_header(doc.get('pgn',''), 'UTCDate')
        if not utcdate:
            
            et = doc.get('end_time')
            if et:
                try:
                    year = datetime.utcfromtimestamp(int(et)).year
                except Exception:
                    year = None
        else:
            
            m = re.match(r'(\d{4})', utcdate)
            if m:
                year = int(m.group(1))
        if year is None:
            
            year = None
        if year:
            accuracy_per_year[year]['sum'] += overall_acc
            accuracy_per_year[year]['count'] += 1

    
    opening_name = None
    
    eco_field = doc.get('eco') or ''
    if eco_field and isinstance(eco_field, str) and eco_field.startswith('http'):
        
        opening_name = eco_field.rstrip('/').split('/')[-1].replace('-', ' ')
    
    if not opening_name:
        eco = parse_pgn_header(doc.get('pgn',''), 'ECO')
        eco_url = parse_pgn_header(doc.get('pgn',''), 'ECOUrl')
        if eco_url:
            opening_name = eco_url.rstrip('/').split('/')[-1].replace('-', ' ')
        elif eco:
            opening_name = eco
    if not opening_name:
        opening_name = 'Unknown'

    opening_stats[opening_name][res] += 1
    opening_stats[opening_name]['count'] += 1

    
    left_book_by = analysis.get('left_book_by')
    if left_book_by:
        if left_book_by == user_color:
            left_book_stats_user[res] += 1
        else:
            left_book_stats_opp[res] += 1

    
    moves = analysis.get('moves', []) if isinstance(analysis.get('moves', []), list) else []
    game_book_moves = sum(1 for m in moves if m.get('in_book'))
    book_moves_total += game_book_moves

    
    blunders = analysis.get('blunders', []) or []
    for b in blunders:
        fen = b.get('fen')
        if fen:
            blunder_positions.append(fen)

    
    for m in moves:
        if m.get('color') != user_color:
            continue
        mt = normalize_move_type(m.get('move_type'))
        movetype_counts[mt] += 1
        
        
        year = None
        et = doc.get('end_time')
        if et:
            try:
                year = datetime.utcfromtimestamp(int(et)).year
            except Exception:
                year = None
        if year:
            movetype_counts_per_year[year][mt] += 1

    
    for m in moves:
        if m.get('color') != user_color:
            continue
        phase = m.get('phase') or 'Unknown'
        acc = m.get('accuracy')
        if isinstance(acc, (int, float)):
            phase_move_acc_sum[phase]['sum'] += acc
            phase_move_acc_sum[phase]['count'] += 1

    
    
    if moves:
        
        left_idx = None
        for idx, m in enumerate(moves):
            if not m.get('in_book', False):
                left_idx = idx
                break
        if left_idx is not None:
            
            seq_moves = moves[left_idx:left_idx+5]
            seq_sans = [m.get('san','?') for m in seq_moves]
            seq_str = ' '.join(seq_sans)
            
            user_accs = [m.get('accuracy') for m in seq_moves if m.get('color') == user_color and isinstance(m.get('accuracy'), (int,float))]
            avg_acc = None
            if user_accs:
                avg_acc = sum(user_accs)/len(user_accs)
            
            opening_followups[opening_name][seq_str].append(avg_acc)




overall_avg_accuracy = (overall_accuracy_sum / overall_accuracy_count) if overall_accuracy_count else None


avg_accuracy_per_year = {}
for y, d in sorted(accuracy_per_year.items()):
    avg_accuracy_per_year[y] = (d['sum'] / d['count']) if d['count'] else None


opening_percentages = {}
for opening, ctr in opening_stats.items():
    c = ctr['count'] or 1
    opening_percentages[opening] = {
        'count': ctr['count'],
        'win_pct': (ctr.get('win',0)/c)*100,
        'loss_pct': (ctr.get('loss',0)/c)*100,
        'draw_pct': (ctr.get('draw',0)/c)*100
    }


opening_best_followups = {}
for opening, seqs in opening_followups.items():
    best_seq = None
    best_avg = None
    for seq_str, acc_list in seqs.items():
        
        vals = [v for v in acc_list if isinstance(v, (int,float))]
        if not vals:
            continue
        avg = sum(vals)/len(vals)
        if best_avg is None or avg > best_avg:
            best_avg = avg
            best_seq = seq_str
    if best_seq is not None:
        opening_best_followups[opening] = {'sequence': best_seq, 'avg_accuracy': best_avg}
    else:
        
        most_common = max(seqs.items(), key=lambda kv: len(kv[1]))[0] if seqs else None
        opening_best_followups[opening] = {'sequence': most_common, 'avg_accuracy': None}



avg_accuracy_per_phase = {}
for phase, d in phase_move_acc_sum.items():
    avg_accuracy_per_phase[phase] = (d['sum'] / d['count']) if d['count'] else None


avg_book_moves_per_game = (book_moves_total / summary['games_analyzed']) if summary['games_analyzed'] else 0


total_move_types = sum(movetype_counts.values()) or 1
movetype_percentages = {mt: {'count': cnt, 'pct': (cnt/total_move_types)*100} for mt,cnt in movetype_counts.items()}


movetype_percentages_per_year = {}
for y, ctr in movetype_counts_per_year.items():
    total = sum(ctr.values()) or 1
    movetype_percentages_per_year[y] = {mt: {'count': cnt, 'pct': (cnt/total)*100} for mt,cnt in ctr.items()}

opponent_bracket_out = {}
for br, ctr in opponent_bracket.items():
    opponent_bracket_out[br] = dict(ctr)

summary_out = {
    'username': USERNAME,
    'games_analyzed': summary['games_analyzed'],
    'win_loss_draw_count': dict(win_loss_draw),
    'win_by_type': dict(win_by_type),
    'loss_by_type': dict(loss_by_type),
    'opponent_bracket_stats': opponent_bracket_out,
    'overall_avg_accuracy': overall_avg_accuracy,
    'avg_accuracy_per_year': avg_accuracy_per_year,
    'opening_percentages': opening_percentages,
    'opening_best_followups': opening_best_followups,
    'left_book_user': dict(left_book_stats_user),
    'left_book_opponent': dict(left_book_stats_opp),
    'avg_accuracy_per_phase': avg_accuracy_per_phase,
    'avg_book_moves_per_game': avg_book_moves_per_game,
    'blunder_positions_concat': blunder_positions,
    'movetype_counts': dict(movetype_counts),
    'movetype_percentages': movetype_percentages,
    'movetype_percentages_per_year': movetype_percentages_per_year,
}

out_path = 'summary_jughead_iv.json'
with open(out_path, 'w') as f:
    json.dump(summary_out, f, indent=2, default=convert_objectid)

print(f"Wrote summary to {out_path}")
print(json.dumps({
    'username': summary_out['username'],
    'games_analyzed': summary_out['games_analyzed'],
    'win_loss_draw_count': summary_out['win_loss_draw_count'],
    'win_by_type': summary_out['win_by_type'],
    'loss_by_type': summary_out['loss_by_type'],
    'overall_avg_accuracy': summary_out['overall_avg_accuracy']
}, indent=2))