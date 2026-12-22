<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Пакетные вычисления с NumPy

Пакетный API вычисляет значения функции принадлежности или степени принадлежности
к термам шкалы сразу для множества координат. Обычные скалярные вызовы сохраняют
независимость от NumPy. Пакетный API появился в 2.1.0. В новом окружении
CPython 3.13 или 3.14 установите [опубликованную версию 2.1.0](https://pypi.org/project/fuzzyroutines/2.1.0/)
с необязательным дополнением NumPy:

```bash
python -m pip install 'fuzzyroutines[numpy]==2.1.0'
python -I -c "from importlib.metadata import version; raise SystemExit(0 if version('fuzzyroutines') == '2.1.0' else 1)"
```

```python
from fuzzyroutines import CreateUniversalFuzzyScale, Triangle, UniversalFuzzyScalePolicy
from fuzzyroutines.batches import EvaluateMembershipBatch, FuzzifyBatch

grades = EvaluateMembershipBatch(Triangle(0.0, 0.5, 1.0), [0.0, 0.25, 0.5], backend="numpy")
assert grades.tolist() == [0.0, 0.5, 1.0]
result = FuzzifyBatch(CreateUniversalFuzzyScale(), [0.0, 0.3, 0.5, 0.7, 1.0], UniversalFuzzyScalePolicy(), backend="numpy")
assert result.termNames == ("Min", "Low", "Med", "High", "Max")
assert result.memberships.shape == (5, 5)
assert result.selected.argmax(axis=-1).tolist() == [0, 1, 2, 3, 4]
```

Для каждой координаты результат содержит все пять степеней принадлежности.
Маска `selected` указывает выбранный терм. В общем случае перед `argmax` проверяйте
`result.selected.any(axis=-1)`: если терм не выбран, вся маска состоит из `False`.
При `tiePolicy="all"` используйте всю маску. `tied` сохраняет все максимальные
термы даже при выборе одного через `first` или `last`. Исторический выбор
последнего точного максимума задаёт `UniversalFuzzyScalePolicy()`; современная
политика по умолчанию выбирает первый.

Входному массиву формы `(rows, columns)` соответствуют степени принадлежности и маски формы
`(rows, columns, terms)`, а также максимальная степень принадлежности формы
`(rows, columns)`. Порядок
последней оси задаёт `termNames`. Вход копируется в float64; допускаются пустые
массивы и срезы. Массив результата отдельной функции принадлежности доступен для
изменения, массивы результата классификации независимы и защищены от записи.
Для изменения создайте `.copy()`.

Поддерживаются восемь встроенных семейств и шкалы из их термов. Параметры и
границы универсальных множеств должны быть числами int/float, точно
представимыми в float64. Логические, комплексные, строковые/объектные и
неконечные координаты отклоняются. Пользовательские, нормализованные и составные
функции остаются в скалярном API. Координата должна принадлежать универсальному
множеству каждого терма. Автоматического выбора способа вычислений, обрезки координат,
нормализации степеней или преобразования их в вероятности нет.

Версия в разработке также принимает `DiscreteMembershipTable` и
`PiecewiseLinearMembership` из `fuzzyroutines.point_membership`. Заданные в
модели координаты и степени принадлежности должны быть числами int/float,
точно представимыми в float64. После преобразования входа таблица принимает
только заданные координаты. Кусочно-линейная функция возвращает заданные
степени в узлах и применяет политику `"zero"`, `"clamp"` или `"error"` за
пределами узлов. В `FuzzifyBatch` каждая координата также должна принадлежать
универсуму каждого терма. Если округление интерполяции может изменить
результат сравнения, вычисление по шкале уточняет затронутые степени
скалярным способом перед применением политики.

Базовая проверяемая конфигурация — Python 3.13/3.14 и NumPy 2.3.5; дополнение
допускает совместимые версии NumPy 2.x. Ошибки описаны в [API](../api/modern/batches.md),
замеры и ограничения — в [отчёте из тега `v2.1.0`](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.1.0/docs/performance/public-batch-comparison.md).
Малые пакеты могут работать медленнее. Подготовленный массив и список Python
имеют разные затраты на преобразование; универсального порога переключения нет.

В [отчёте о дорелизных замерах из тега `v2.1.0`](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.1.0/docs/performance/installed-batch-results.md) указаны хеш wheel, время выполнения, расход памяти и затраты на импорт и установку NumPy. Отдельно приведены результаты для небольших групп входов из публичных тестов потребителя.

[![Измеренное отношение времени скалярного и пакетного вычисления](../../en/assets/figures/numpy-batch-speed.svg)](../../en/assets/figures/numpy-batch-speed.svg)
