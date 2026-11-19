# -*- coding: utf-8 -*-
"""Протоколы 17.11.2026 (Тензор — ЯрЭнерго, игра 108) и 18.11.2026
(Кристалл — Время звезд, игра 102). Соревнование 5 «Звезда Отечества (Любитель)».

Без --apply ничего не пишет: печатает сверку и откатывает транзакцию.
"""
import asyncio
import sys

from sqlalchemy import select

from app.db.session import async_session_maker
from app.models import Competition, CompetitionPlayer, Game, Player, Team
from app.schemas.game import GameEventIn, PlayerStatLine, ProtocolRequest
from app.services import game_service

APPLY = "--apply" in sys.argv
COMP = 5

TENZOR, YARENERGO = 19, 20
KRISTALL, VREMYA = 17, 8

# --- дозаявки, решённые отдельно -------------------------------------------
ADD_TO_ROSTER = [
    # (player_id, имя для сверки, team_id, номер)
    (638, "Шиханов Клим", KRISTALL, 29),
    (487, "Лойко Максим", VREMYA, 86),
]

# --- игра 108: 17.11, Тензор «А» — ЯрЭнерго «Б» -----------------------------
R108 = {
    TENZOR: {
        22: (726, "Орехов Владимир"),
        8: (728, "Бардашов Павел"),
        11: (729, "Пузырев Евгений"),
        14: (733, "Орлов Андрей"),
        24: (481, "Платонов Егор"),
        72: (394, "Копылов Иван"),
        78: (478, "Зубов Артем"),
        87: (732, "Туриев Андрей"),
        89: (740, "Горев Максим"),
        92: (736, "Коквин Алексей"),
        96: (734, "Смирнов Алексей"),
        97: (359, "Гусев Илья"),
        99: (735, "Пахолков Алексей"),
    },
    YARENERGO: {
        83: (504, "Канев Данил"),
        1: (658, "Россинский Богдан"),
        6: (346, "Уханов Алексей"),
        7: (339, "Осипов Станислав"),
        11: (341, "Сачков Максим"),
        15: (642, "Зайцев Кирилл"),
        17: (656, "Осипов Дмитрий"),
        21: (333, "Коробицын Леонид"),
        22: (660, "Гарцев Антон"),
        25: (653, "Кудряшов Антон"),
        33: (765, "Генкал Виталий"),
        37: (744, "Губинский Артем"),
        44: (659, "Лукашин Павел"),
        47: (338, "Нелин Илья"),
        69: (651, "Попов Никита"),
        77: (654, "Лебедев Артем"),
        88: (649, "Морозов Михаил"),
        90: (336, "Кочнев Максим"),
        99: (643, "Лебедев Алексей"),
    },
}
# (мин, сек, тип, команда, №, П1, П2, штрафные минуты)
E108 = [
    (10, 0, "penalty", TENZOR, 11, None, None, 2),      # 30 — подножка
    (11, 43, "penalty", YARENERGO, 25, None, None, 2),  # 35 — сдвиг ворот
    (19, 46, "penalty", YARENERGO, 88, None, None, 2),  # 40 — удар клюшкой
    (18, 10, "goal", YARENERGO, 1, None, None, 0),
    (36, 0, "goal", TENZOR, 72, None, None, 0),
    (52, 31, "penalty", YARENERGO, 17, None, None, 2),  # 30 — подножка
    (54, 25, "goal", TENZOR, 11, 89, None, 0),          # ИС +1
    (55, 10, "goal", TENZOR, 72, 78, 11, 0),
    (58, 39, "penalty", TENZOR, 11, None, None, 2),     # 6 — грубость
    (59, 0, "empty_net", YARENERGO, 83, None, None, 0),
    (59, 50, "goal", TENZOR, 72, 97, None, 0),          # ИС ПВ
]
GOALIES108 = {
    TENZOR: {22: (60, 1)},
    YARENERGO: {83: (59, 3)},
}

# --- игра 102: 18.11, Кристалл «А» — Время звезд «Б» ------------------------
R102 = {
    KRISTALL: {
        83: (767, "Соколов Сергей"),
        2: (279, "Ценев Денис"),
        3: (507, "Мартыненко Никита"),
        4: (459, "Шильников Родион"),
        11: (291, "Маров Максим"),
        12: (553, "Шахаров Сергей"),
        15: (763, "Пологих Олег"),
        23: (282, "Блохин Роман"),
        24: (551, "Зуев Роман"),
        29: (638, "Шиханов Клим"),
        33: (556, "Никифоров Руслан"),
        75: (283, "Яныгин Игорь"),
        77: (294, "Кропин Павел"),
        88: (321, "Чистяков Николай"),
        93: (547, "Сафронов Александр"),
        97: (546, "Смирнов Николай"),
        98: (550, "Палитов Анатолий"),
    },
    VREMYA: {
        92: (604, "Едемский Вадим"),
        2: (570, "Тюренков Вячеслав"),
        7: (438, "Лосев Игорь"),
        9: (743, "Соболев Андрей"),
        10: (641, "Князев Артем"),
        11: (757, "Шипилов Егор"),
        14: (640, "Орлова Екатерина"),
        23: (172, "Казунин Дмитрий"),
        30: (756, "Павлов Руслан"),
        34: (434, "Подручный Алексей"),
        40: (430, "Горев Артем"),
        44: (603, "Коленкина Ника"),
        76: (742, "Закиров Арсений"),
        86: (487, "Лойко Максим"),
        91: (428, "Нищев Артем"),
        99: (495, "Паутов Антон"),
    },
}
E102 = [
    (2, 30, "goal", VREMYA, 23, 10, None, 0),
    (14, 0, "goal", VREMYA, 9, None, None, 0),
    (22, 20, "goal", VREMYA, 76, None, None, 0),
    (26, 24, "penalty", KRISTALL, 3, None, None, 2),   # 30 — подножка
    (32, 0, "goal", VREMYA, 11, 76, 9, 0),
    (33, 10, "goal", KRISTALL, 97, 23, None, 0),
    (42, 10, "goal", VREMYA, 76, 92, None, 0),
    (43, 20, "goal", VREMYA, 23, 34, None, 0),
    (48, 30, "penalty", KRISTALL, 88, None, None, 2),  # 14 — задержка клюшкой
    (53, 20, "penalty", VREMYA, 11, None, None, 2),    # 26 — неспортивное поведение
    (53, 20, "penalty", VREMYA, 11, None, None, 20),   # 9 — дисциплинарный до конца матча
    (57, 0, "goal", KRISTALL, 2, 15, None, 0),
]
GOALIES102 = {
    KRISTALL: {83: (60, 6)},
    VREMYA: {92: (60, 2)},
}

GOAL_TYPES = {"goal", "shootout_goal"}


def build(rosters, raw, goalies, team_a, team_b):
    lines, events = [], []
    for team_id, mapping in rosters.items():
        for num, (pid, _name) in mapping.items():
            g = goalies.get(team_id, {}).get(num)
            lines.append(
                PlayerStatLine(
                    player_id=pid,
                    team_id=team_id,
                    is_goalie=g is not None,
                    minutes_played=g[0] if g else None,
                    goals_against=g[1] if g else None,
                )
            )
    for mm, ss, etype, team_id, num, a1, a2, pim in raw:
        mapping = rosters[team_id]
        events.append(
            GameEventIn(
                type=etype,
                team_id=team_id,
                time_seconds=mm * 60 + ss,
                player_id=mapping[num][0],
                assist1_player_id=mapping[a1][0] if a1 is not None else None,
                assist2_player_id=mapping[a2][0] if a2 is not None else None,
                penalty_minutes=pim or None,
            )
        )
    score = {team_a: 0, team_b: 0}
    periods = {team_a: [0, 0, 0], team_b: [0, 0, 0]}
    pims = {team_a: 0, team_b: 0}
    for ev in events:
        if ev.type in GOAL_TYPES:
            score[ev.team_id] += 1
            p = min(ev.time_seconds // 1200, 2)
            periods[ev.team_id][p] += 1
        elif ev.type == "penalty":
            pims[ev.team_id] += ev.penalty_minutes or 0
    return lines, events, score, periods, pims


async def main():
    async with async_session_maker() as db:
        comp = await db.get(Competition, COMP)
        print("соревнование %s: %s" % (COMP, comp.name))

        # 1. дозаявки
        for pid, name, team_id, number in ADD_TO_ROSTER:
            player = await db.get(Player, pid)
            team = await db.get(Team, team_id)
            assert player is not None, "нет игрока %s" % pid
            assert player.full_name == name, "id %s: в базе %r, ждали %r" % (
                pid,
                player.full_name,
                name,
            )
            row = (
                await db.execute(
                    select(CompetitionPlayer).where(
                        CompetitionPlayer.competition_id == COMP,
                        CompetitionPlayer.team_id == team_id,
                        CompetitionPlayer.player_id == pid,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                db.add(
                    CompetitionPlayer(
                        competition_id=COMP, team_id=team_id, player_id=pid, number=number
                    )
                )
                print("дозаявка: %s (%s) -> %s №%s" % (name, pid, team.name, number))
            else:
                print("уже в заявке: %s (%s) -> %s №%s" % (name, pid, team.name, row.number))
        await db.flush()

        # 2. стороны по бумажному протоколу + сами протоколы
        plan = [
            (108, TENZOR, YARENERGO, R108, E108, GOALIES108),
            (102, KRISTALL, VREMYA, R102, E102, GOALIES102),
        ]
        for game_id, team_a, team_b, rosters, raw, goalies in plan:
            game = await db.get(Game, game_id)
            assert game is not None, "нет игры %s" % game_id
            assert game.competition_id == COMP
            assert {game.team_a_id, game.team_b_id} == {team_a, team_b}, (
                "игра %s: в базе команды %s/%s" % (game_id, game.team_a_id, game.team_b_id)
            )
            name_a = (await db.get(Team, team_a)).name
            name_b = (await db.get(Team, team_b)).name
            print("\n=== игра %s: %s %s, %s ===" % (game_id, game.date, game.time, game.location))
            if game.team_a_id != team_a:
                print("  стороны: было %s — %s, ставим %s — %s" % (name_b, name_a, name_a, name_b))
                game.team_a_id, game.team_b_id = team_a, team_b
                await db.flush()
            else:
                print("  стороны: %s — %s (как в календаре)" % (name_a, name_b))

            # сверка имён по заявке соревнования
            for team_id, mapping in rosters.items():
                roster = {
                    r.player_id: r
                    for r in (
                        await db.execute(
                            select(CompetitionPlayer).where(
                                CompetitionPlayer.competition_id == COMP,
                                CompetitionPlayer.team_id == team_id,
                            )
                        )
                    ).scalars()
                }
                for num, (pid, name) in sorted(mapping.items()):
                    player = await db.get(Player, pid)
                    assert player is not None, "нет игрока %s" % pid
                    assert player.full_name == name, "id %s: в базе %r, ждали %r" % (
                        pid,
                        player.full_name,
                        name,
                    )
                    if pid not in roster:
                        print("  ВНИМАНИЕ: %s (%s) не в заявке команды %s" % (name, pid, team_id))
                    elif roster[pid].number != num:
                        print(
                            "  номер: %s — в заявке №%s, в протоколе №%s (заявку не трогаем)"
                            % (name, roster[pid].number, num)
                        )

            lines, events, score, periods, pims = build(rosters, raw, goalies, team_a, team_b)
            print("  счёт %s:%s" % (score[team_a], score[team_b]))
            print("  по периодам A %s, B %s" % (periods[team_a], periods[team_b]))
            print("  штраф A %s, B %s" % (pims[team_a], pims[team_b]))
            print("  строк участия %s, событий %s" % (len(lines), len(events)))
            for team_id, gs in goalies.items():
                for num, (mins, ga) in gs.items():
                    pid, nm = rosters[team_id][num]
                    print("    вратарь %s №%s %s: %s мин, пропустил %s" % (team_id, num, nm, mins, ga))

            await game_service.save_protocol(
                db,
                game,
                ProtocolRequest(
                    score_team_a=score[team_a],
                    score_team_b=score[team_b],
                    bullet_win_team_id=None,
                    stat_lines=lines,
                    events=events,
                    team_stats=None,
                ),
            )
            await db.flush()
            print("  статус: %s, счёт в базе %s:%s" % (game.status, game.score_team_a, game.score_team_b))

        if APPLY:
            await db.commit()
            print("\nЗаписано.")
        else:
            await db.rollback()
            print("\nDry-run: ничего не записано. Запустить с --apply.")


asyncio.run(main())
