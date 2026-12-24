# anki-mcq-customizer

AnkiのMultiple-Choice Question（選択式問題）の学習・回答画面をカスタマイズするPC版Anki用アドオン。

- 対象カードでは「解答を表示」を隠し、選択肢を押すと解説を表示します。
- 解答後は下部バーの中央に「次の問題へ」を表示します。押すと、正解は「普通」、不正解は「もう一度」としてAnkiの復習履歴に記録します。

## 動作条件

デッキを問わず、以下の連携に対応したカードテンプレートで動作します。テンプレートはAnkiのコレクションで管理します。同じテンプレートを使うカードにはすべて適用されます。

正答は `CorrectOptionIndex` に1から選択肢数までの半角整数で保存します。前後の空白は無視します。欠落や範囲外の値は警告し、Anki標準の手動評価を残します。

### テンプレートとの連携

1. 表面に `id="mcq-choice-options"` の選択肢欄を置きます。アドオンは `id="mcq-choice-desktop"` の非表示要素に `data-card` としてカードIDを渡します。IDは文字列のまま扱います。
2. クリック処理を登録してから `pycmd("mcq-ready:" + cardId + ":" + choices.length)` を送ります。準備完了の通知がなければ標準操作が使えます。
3. 非表示要素に `data-active="1"` が付いたら、選択時に `pycmd("mcq-select:" + cardId + ":" + option)` を送ります。番号は1始まりです。
4. 裏面では同じ非表示要素の `data-selected` から選択番号を読み取り、解説を表示します。評価は下部バーの「次の問題へ」が担当します。

### 動作確認

- 正解・不正解のそれぞれで「次の問題へ」を押し、カード情報で「普通」「もう一度」が各1回だけ記録されることを確認します。
- 選択前のスペースキーや解説表示中の数字キーで回答が記録されないことを確認します。
- 対象外カード、正答が空のカード、直前に回答したカードを再表示した場合も確認します。
- Anki更新時は `Reviewer._showAnswer`、`_answerButtons`、`_answerCard` の互換性も確認します。

## セットアップ

Ankiを終了してから、PowerShellで使用中の `addons21` にディレクトリジャンクションを作ります。以下の2つのパスは環境に合わせて変更してください。

```powershell
New-Item -ItemType Junction -Path 'C:\path\to\AnkiDataFolder\addons21\anki_mcq_customizer' -Target 'C:\path\to\anki-mcq-customizer'
```

Ankiを起動し直すと、リポジトリのアドオンを読み込みます。旧フォルダから切り替える場合は、同じアドオンを二重に読み込まないよう、旧フォルダを `addons21` の外に退避してください。
