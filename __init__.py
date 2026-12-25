"""選択式カードの正誤をAnkiの標準スケジューラに記録する。"""

import functools
import re
from typing import Any

from anki.cards import Card
from aqt import gui_hooks, mw
from aqt.reviewer import Reviewer, ReviewerBottomBar
from aqt import utils


# テンプレートと共有する識別子。デッキを移動しても同じ形式のカードを扱える。
OPTIONS_MARKER = "mcq-choice-options"
CORRECT_FIELD = "CorrectOptionIndex"
# WebViewから受け取る数値は、整数変換の前に桁数を制限する。
MAX_COUNT_DIGITS = 9
POSITIVE_INTEGER = re.compile(r"[1-9][0-9]*")

READY = "mcq-ready"
SELECT = "mcq-select"
NEXT = "mcq-next"
def next_button_html(reviewer: Reviewer) -> str:
    """「次の問題へ」ボタンと、設定が有効な場合はAnki標準の残り枚数を返す。"""
    remaining_fn = getattr(reviewer, "_remaining", None)
    remaining = remaining_fn() if callable(remaining_fn) else ""
    stat = f'<span class="stattxt">{remaining}</span>' if remaining else ""
    return (
        '<center><table cellpadding=0><tr><td class=stat2 align=center>'
        '<button id="defease" type="button"'
        f" onclick='this.disabled = true; pycmd(\"{NEXT}\");'>"
        f"次の問題へ{stat}</button>"
        "</td></tr></table></center>"
    )

# Reviewer.rating_from_ease が受け取るボタン番号（スケジューラの列挙値とは異なる）。
AGAIN = 1
GOOD = 3


def prepare_card(html: str, card: Card, kind: str) -> str:
    """カードの表示面に応じてテンプレートに連携情報を渡す。

    Args:
        html: Ankiが生成したカードのHTML。
        card: 表示するカード。
        kind: Ankiが通知する表示種別。

    Returns:
        対象の表面にはカードID、裏面には選択番号を追加したHTML。
        連携が不要な場合は元のHTMLを返す。
    """
    if kind not in ("reviewQuestion", "reviewAnswer"):
        return html
    reviewer = mw.reviewer
    if kind == "reviewQuestion":
        # 同じカードを再表示した場合も前回の選択を引き継がない。
        reviewer._mcq_card = None
        reviewer._mcq_selected = None
        reviewer._mcq_pending = card if OPTIONS_MARKER in html else None
        if reviewer._mcq_pending:
            return (
                f'<span id="mcq-choice-desktop" data-card="{card.id}"'
                ' hidden></span>' + html
            )
    elif card is reviewer.card:
        selected = selected_option(reviewer)
        if selected:
            return (
                f'<span id="mcq-choice-desktop" data-selected="{selected}"'
                ' hidden></span>' + html
            )
    return html


def is_active(reviewer: Reviewer) -> bool:
    """表示中のカードで選択式回答が有効かを返す。"""
    active_card = getattr(reviewer, "_mcq_card", None)
    return active_card is not None and active_card is reviewer.card


def selected_option(reviewer: Reviewer) -> str | None:
    """表示中のカードの選択番号を返す。未選択または対象外ならNoneを返す。"""
    return reviewer._mcq_selected if is_active(reviewer) else None


def valid_option(value: str, count: int) -> bool:
    """テンプレートの番号は1始まりの半角整数。先頭のゼロも許可しない。"""
    return (
        len(value) <= len(str(count))
        and POSITIVE_INTEGER.fullmatch(value) is not None
        and int(value) <= count
    )


def enable_choices(reviewer: Reviewer, count: str) -> None:
    """選択肢と正答がそろった場合に限り標準の解答ボタンを隠す。

    Args:
        reviewer: 出題中の復習画面。
        count: イベント登録後にテンプレートから届いた選択肢数の文字列。
    """
    if len(count) > MAX_COUNT_DIGITS or not POSITIVE_INTEGER.fullmatch(count):
        return

    option_count = int(count)
    note = reviewer.card.note()
    correct = note[CORRECT_FIELD].strip() if CORRECT_FIELD in note else ""
    if not valid_option(correct, option_count):
        utils.tooltip("CorrectOptionIndex が不正です。標準のボタンで評価してください。")
        return

    reviewer._mcq_card = reviewer.card
    reviewer._mcq_count = option_count
    reviewer._mcq_correct = correct
    reviewer.web.eval(
        'document.getElementById("mcq-choice-desktop")'
        '?.setAttribute("data-active", "1");'
    )
    reviewer.bottom.web.eval(
        '(() => {'
        ' const btn = document.getElementById("ansbut");'
        ' if (!btn) return;'
        ' const stat = btn.querySelector(".stattxt");'
        ' if (stat) {'
        '   stat.style.cssText = "position:static;transform:none;";'
        '   btn.parentNode?.insertBefore(stat, btn);'
        ' }'
        ' btn.style.setProperty("display", "none", "important");'
        '})();'
    )


def select_option(reviewer: Reviewer, option: str) -> None:
    """最初の有効な選択を保存し、Ankiの標準処理で解答を表示する。"""
    if not is_active(reviewer) or selected_option(reviewer):
        return
    if not valid_option(option, reviewer._mcq_count):
        return
    reviewer._mcq_selected = option
    original_show_answer(reviewer)


def record_answer(reviewer: Reviewer, selected: str) -> None:
    """「次の問題へ」からの評価だけを通し、履歴の更新はAnkiに任せる。"""
    ease = GOOD if selected == reviewer._mcq_correct else AGAIN
    reviewer._mcq_recording = True
    try:
        reviewer._answerCard(ease)
    finally:
        reviewer._mcq_recording = False
        # 処理を受け付けるとAnkiはtransitionに移る。キャンセル時は再操作を許可する。
        if reviewer.state == "answer":
            reviewer.bottom.web.eval(
                'document.getElementById("defease")'
                '?.removeAttribute("disabled");'
            )


def handle_message(
    handled: tuple[bool, Any], message: str, context: object
) -> tuple[bool, Any]:
    """カード本体と下部バーから届くメッセージを振り分ける。

    Args:
        handled: 先行フックの処理済みフラグと返却値。
        message: WebViewから届いたコマンド文字列。
        context: 送信元のWebViewに関連付けられたオブジェクト。

    Returns:
        このアドオンが受け付けた場合は (True, None)、それ以外は元の結果。
    """
    if handled[0]:
        return handled
    if isinstance(context, ReviewerBottomBar):
        context = context.reviewer
    if not isinstance(context, Reviewer) or not context.card:
        return handled

    if message == NEXT and context.state == "answer":
        selected = selected_option(context)
        if selected:
            record_answer(context, selected)
            return True, None
    if context.state != "question":
        return handled

    # 画面切り替え後に届いた別カードの通知は無視する。
    command, _, payload = message.partition(":")
    card_id, _, value = payload.partition(":")
    if card_id != str(context.card.id):
        return handled

    pending_card = getattr(context, "_mcq_pending", None)
    if command == READY and context.card is pending_card:
        context._mcq_pending = None
        enable_choices(context, value)
    elif command == SELECT:
        select_option(context, value)
    else:
        return handled
    return True, None


def require_next_button(
    allowed: tuple[bool, int], reviewer: Reviewer, card: Card
) -> tuple[bool, int]:
    """選択後に数字キーなどで評価が上書きされるのを防ぐ。

    Args:
        allowed: 先行フックが返した回答の許可フラグと評価番号。
        reviewer: 回答操作を受けた復習画面。
        card: Ankiのフックが渡す評価対象カード。

    Returns:
        「次の問題へ」以外の評価は選択後に限って拒否し、評価番号は維持する。
    """
    recording = getattr(reviewer, "_mcq_recording", False)
    if selected_option(reviewer) and not recording:
        return False, allowed[1]
    return allowed


# 解答表示の抑止と下部バーのHTML差し替えにはReviewerの内部メソッドを使う。
original_show_answer = Reviewer._showAnswer
original_answer_buttons = Reviewer._answerButtons


@functools.wraps(original_show_answer)
def show_answer(reviewer: Reviewer) -> None:
    """選択待ちの間だけ標準の解答表示を抑止する。"""
    if reviewer.state != "question" or not is_active(reviewer):
        original_show_answer(reviewer)


@functools.wraps(original_answer_buttons)
def answer_buttons(reviewer: Reviewer) -> str:
    """選択済みの解答画面では標準の評価ボタンを「次の問題へ」に置き換える。"""
    if reviewer.state == "answer" and selected_option(reviewer):
        return next_button_html(reviewer)
    return original_answer_buttons(reviewer)


Reviewer._showAnswer = show_answer
Reviewer._answerButtons = answer_buttons
gui_hooks.card_will_show.append(prepare_card)
gui_hooks.reviewer_will_answer_card.append(require_next_button)
gui_hooks.webview_did_receive_js_message.append(handle_message)
