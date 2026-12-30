<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Преобразование текстовых файлов FIS из командной строки

Команда `fis validate` проверяет файл FIS 2.0 в кодировке UTF-8 и выводит
список входов и выходов, а также число правил. Команда `fis convert`
преобразует модель в конфигурацию v1 и обратно. Сохраните исходный файл.
В примерах используются синтетические данные и вычисления на Python.
Проверка обоих направлений в MATLAB ещё предстоит.

Запускайте команды в Bash из корня репозитория. Установите дополнения
`config` и `yaml`. Формат определяется по расширению файла. При каждом
преобразовании указывайте `--discard-metadata`. Так вы подтверждаете потерю
исходного оформления и тех имён, для которых в целевом формате нет поля.
Для замены существующего файла нужен флаг `--overwrite`. Входной и
выходной файлы должны быть разными.

## Один выход Сугено через YAML

[Модуль чтения моделей Сугено](../api/modern/fis.md) поддерживает
постоянные и аффинные заключения. При `input1=2` результат равен **4**.
При экспорте из созданного проекта выбираем `fisModel`. Для скалярной
модели Сугено укажите имя выхода в `--output-name`. В скалярной модели
Мамдани используется имя её выходной переменной.

```bash
fisScratch=$(mktemp -d)
fisFixture=docs/adr/evidence/0028/weighted-response.fis

python -m fuzzyroutines fis validate --input "$fisFixture" --no-firing raise
python -m fuzzyroutines fis convert --input "$fisFixture" --output "$fisScratch/response.yaml" \
  --no-firing raise --discard-metadata
python -m fuzzyroutines infer --project "$fisScratch/response.yaml" --input input1=2
python -m fuzzyroutines fis convert --input "$fisScratch/response.yaml" --output "$fisScratch/response.fis" \
  --model fisModel --name weighted_response --output-name response --discard-metadata
python -m fuzzyroutines fis validate --input "$fisScratch/response.fis" --no-firing raise
```

## Два выхода Мамдани через JSON

[Модуль чтения моделей Мамдани](../api/modern/mamdani-fis.md) использует
свой интервал интегрирования для каждого выхода. При `input1=0.25`
первое правило влияет только на `output1`. Второе правило с весом `0.5`
влияет на оба выхода. Ожидаемые центроиды в порядке вывода равны
$527/1464$ (примерно 0,35997) и $11$.

```bash
fisScratch=$(mktemp -d)
fisFixture=tests/fixtures/fis/mamdani-two-outputs.fis

python -m fuzzyroutines fis validate --input "$fisFixture" --no-firing raise
python -m fuzzyroutines fis convert --input "$fisFixture" --output "$fisScratch/responses.json" \
  --no-firing raise --discard-metadata
python -m fuzzyroutines compose --project "$fisScratch/responses.json" --input input1=0.25
python -m fuzzyroutines fis convert --input "$fisScratch/responses.json" --output "$fisScratch/responses.fis" \
  --name 'Two response shapes' --rule-order rule1 --rule-order rule2 --discard-metadata
python -m fuzzyroutines fis validate --input "$fisScratch/responses.fis" --no-firing raise
```

## Что можно преобразовать в обоих направлениях

- Используйте плоские правила типа 1 со связкой И (`min`, `prod`) или ИЛИ
  (`max`, `probor`). В модели Мамдани для импликации доступны `min` или
  `prod`, для агрегации — `max` или `probor`, для дефаззификации — `centroid`.
  В модели Сугено используются `prod`, `sum` и `wtaver` соответственно.
  При `--no-firing raise` отсутствие отклика вызывает ошибку нечёткого вывода.
- Для скалярного проекта подходят JSON и YAML. Для нескольких выходов
  используйте [композицию в JSON](../api/modern/composition.md) с режимом
  `fail-fast`, общим отображением входов, одним семейством моделей и
  одинаковыми операторами. В композиции Сугено имя каждого выхода
  должно соответствовать шаблону `[A-Za-z][A-Za-z0-9_-]{0,63}`.
- Для композиции повторите `--rule-order` для каждого правила в исходном
  общем порядке.
  В каждом компоненте порядок используемых им правил должен совпадать
  с общим. [Модуль записи](../api/modern/fis-writer.md) проверяет, можно
  ли представить модель в FIS. Именованные единицы измерения и особые
  настройки центроида экспортировать нельзя.

Результат в формате JSON поступает в стандартный поток вывода. При ошибке
проверьте поток ошибок и код завершения. Коды 2–6 соответствуют ошибке
вызова, конфигурации, вычисления, доступа к файлу и отсутствию нужного
дополнения. Диагностика ошибок профиля FIS содержит
`detailCategory`, `path` и `line`
(значение null, если ошибка не привязана к строке).
Если при коде 5 в сообщении есть `already published`, целевой файл записан,
но удалить временную жёсткую ссылку не удалось. Перед повторным запуском
проверьте оба пути из сообщения.
