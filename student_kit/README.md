# Connect-4 · Data for AI

Соберите свои примеры хороших ходов. Пример в starter.npz содержит случайные ходы и показывает формат файла. Меняйте данные и отправляйте свой .npz на странице соревнования. Сервер обучает одну и ту же модель заново для каждой попытки. 

**Достаточно одного датасета. Число попыток не ограничено. В зачёт идёт лучший результат команды.** Используйте одно и то же имя и пароль команды. Каждый файл проверяется отдельно. Более низкий результат не заменит лучший.

## Формат

От 50 до 4 000 пар «позиция до хода и выбранный столбец». В файле ровно два массива NumPy.

- boards — int8, (N, 6, 7). 0 — пусто, +1 — фишки того, кто ходит, −1 — соперника. Строка 0 сверху. Фишки падают вниз. У соперника столько же фишек или на одну больше. Исключите завершённые партии.
- actions — int8 или int64, (N,). Номер свободного для хода столбца от 0 слева до 6 справа. Как минимум в 10 позициях должен быть выбор из двух или более столбцов.

## Как прочитать и записать файл

Установите NumPy командой `python -m pip install numpy`. В папке с примером запустите следующий код.

```python
import numpy as np

with np.load("starter.npz", allow_pickle=False) as data:
    boards, actions = data["boards"], data["actions"]
print(boards[0], actions[0])
# Замените boards и actions своими примерами.
np.savez_compressed("my_data.npz", boards=boards, actions=actions)
```

Можно использовать любые инструменты и LLM для подготовки данных.

## English

Build your own examples of good moves. The random moves in starter.npz illustrate the file format. Submit only your .npz through the challenge page. The server trains the same model from scratch on each dataset. 

**One dataset is enough. You have unlimited attempts. Only your team’s best score counts.** Reuse your team name and passphrase. Each file is scored separately. A lower score cannot replace your best.

Use exactly two NumPy arrays with 50–4,000 examples. Each board shows the position before the move, with the top row first. Use +1 for the player to move, −1 for the opponent, and 0 for empty cells. The opponent has the same number of pieces or one more. Respect gravity and exclude finished games. Choose a non-full column from 0 on the left to 6 on the right. Include at least 10 positions with two or more legal moves.

- boards — int8, (N, 6, 7)
- actions — int8 or int64, (N,)

Install NumPy and use the example above to read and save your own data. Tools and LLMs are allowed for data preparation.
