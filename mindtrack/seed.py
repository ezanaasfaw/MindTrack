"""Synthetic data for the "Launch demo" button.

The generator is seeded with the profile id, so a given demo is reproducible. Mood and energy
are loosely tied to the day's activities so the Insights page has real patterns to show.
No personal information is involved.
"""
import random
from datetime import timedelta

from .config import monday

# (name, category_id, duration range in minutes, start-hour range, tags, sample notes)
TYPES = [
    ('Walking',       1, (20, 60),  (7, 18),  ['outdoors', 'morning'],   ['Around the lake', 'Podcast walk']),
    ('Workout',       1, (30, 70),  (6, 19),  ['strength', 'cardio'],    ['Leg day', 'Intervals']),
    ('Meditation',    4, (10, 25),  (6, 22),  ['calm'],                  ['Breathing exercise']),
    ('Studying',      2, (45, 150), (9, 21),  ['focus', 'exam-prep'],    ['Databases', 'Problem set']),
    ('Reading',       6, (20, 60),  (19, 23), ['evening'],               ['Before bed']),
    ('Cooking',       6, (25, 50),  (17, 19), ['friends'],               ['Pasta night']),
    ('Socializing',   3, (45, 150), (12, 21), ['friends', 'outdoors'],   ['Coffee catch-up', 'Game night']),
    ('Part-time job', 5, (120, 240), (9, 15), [],                        ['Front desk']),
]
COMMENTS = {1: ['Rough day'], 2: ['Tired', 'Stressed'], 3: ['Pretty average'],
            4: ['Good day', 'Productive'], 5: ['Great day', 'Felt calm and focused']}


def seed(d, user_id, today, days=42):
    rng = random.Random(user_id)
    for i, (name, category, *_rest) in enumerate(TYPES, 1):
        d.execute('INSERT INTO activity_type VALUES (?,?,?,?,0)', (user_id, i, category, name))

    tag_ids, log_id = {}, 0
    for offset in range(days):
        day = today - timedelta(days=offset)
        done = {}  # type index -> minutes that day
        # Always active for the most recent 9 days (a visible streak), then occasional rest days.
        if offset < 9 or rng.random() < 0.8:
            for t in rng.sample(range(len(TYPES)), rng.choice([1, 2, 2, 3])):
                _name, _cat, (lo, hi), (h0, h1), tags, notes = TYPES[t]
                minutes = rng.randrange(lo, hi + 1, 5)
                done[t] = minutes
                log_id += 1
                start = '%02d:%02d' % (rng.randint(h0, h1), rng.choice([0, 15, 30, 45]))
                note = rng.choice(notes) if rng.random() < 0.5 else ''
                d.execute('INSERT INTO activity_log VALUES (?,?,?,?,?,?,?)',
                          (user_id, log_id, t + 1, day.isoformat(), start, minutes, note))
                if tags and rng.random() < 0.6:
                    tag = rng.choice(tags)
                    if tag not in tag_ids:
                        tag_ids[tag] = len(tag_ids) + 1
                        d.execute('INSERT INTO activity_tag VALUES (?,?,?)', (user_id, tag_ids[tag], tag))
                    d.execute('INSERT INTO activity_log_tag VALUES (?,?,?)', (user_id, log_id, tag_ids[tag]))

        # Leave today's check-in empty so the demo can show the check-in flow live.
        if offset == 0 or rng.random() < 0.1:
            continue
        active = lambda *names: any(TYPES[t][0] in names for t in done)
        mood = 3.2 + 0.8 * active('Walking', 'Workout') + 0.5 * active('Socializing') \
            + 0.4 * active('Meditation') - 0.5 * (done.get(3, 0) > 100) + rng.gauss(0, 0.7)
        energy = 3.1 + 0.9 * active('Workout') + 0.4 * active('Walking') \
            - 0.4 * active('Part-time job') + rng.gauss(0, 0.8)
        mood, energy = (min(5, max(1, round(x))) for x in (mood, energy))
        comment = rng.choice(COMMENTS[mood]) if rng.random() < 0.4 else ''
        d.execute('INSERT INTO daily_check_in VALUES (?,?,?,?,?)',
                  (user_id, day.isoformat(), mood, energy, comment))

    # Goals: this week (Health category, Meditation type, Academic category) and last week.
    this_week, last_week = monday(today), monday(today) - timedelta(days=7)
    d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)', (user_id, 1, this_week.isoformat(), 150, 1, None))
    d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)', (user_id, 2, this_week.isoformat(), 60, None, 3))
    d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)', (user_id, 3, this_week.isoformat(), 300, 2, None))
    d.execute('INSERT INTO weekly_goal VALUES (?,?,?,?,?,?)', (user_id, 4, last_week.isoformat(), 150, 1, None))
