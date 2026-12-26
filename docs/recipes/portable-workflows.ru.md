<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Шесть примеров в одном проекте

[English](portable-workflows.md) · [Карта сценариев](workflow-scenario-map.ru.md)

Используйте исходники ветки 2.2 и соответствующий установленный пакет с
дополнениями `config`, `yaml` и `plot`. Команды рассчитаны на запуск из
корня репозитория. Для работы в консоли достаточно скопировать
[workflows.yaml](../../examples/workflows.yaml) или
[workflows.json](../../examples/workflows.json) и изменить путь в командах.
Для повторного экспорта укажите свободные имена файлов.

```sh
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale room --x 24
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale severity --x 65
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale alarm --x 100
fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
fuzzyroutines infer --project examples/workflows.yaml --evaluation score
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale alarm --x 80
fuzzyroutines membership --project examples/workflows.yaml --model measure --scale sensor --term vibration --x 10
fuzzyroutines infer --project examples/workflows.yaml --evaluation vent
fuzzyroutines plot --project examples/workflows.yaml --model measure --scale room --output room.svg
fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation score --output score.svg
fuzzyroutines plot --project examples/workflows.yaml --model vent --response --axis heat=0:1:9 --axis humidity=0:1:9 --output vent.svg
```

1. При 24 °C степени принадлежности равны 2/3 и 1/8. Побеждает Comfort. При 0 °C обе степени равны нулю.
2. При индексе 65 из 100 получаем 0, 0,4 и 9/32. Наибольшее значение ниже порога 0,45, поэтому метка не выбрана. При 50 степень принадлежности среднему уровню равна единице.
3. При 100 °C степени предупреждения и критического состояния равны 1 и 0,5. Остаточное предупреждение равно `min(1, 1 − 0.5) = 0.5`.
4. После отсечения максимум двух функций равен 0,75 до точки 0,25, затем `1 − x` до точки 0,75 и далее 0,25. Площадь равна 1/2, первый момент равен 37/192. Центроид равен 37/96 с допуском 1e-10.
5. Нормированные веса правил Сугено дают `0.6 × 0.2 + 0.4 × 0.625 = 0.37`.
6. При 80 °C и 10 мм/с получаем 0,5 и 0,75. Минимум даёт 0,5, произведение даёт 0,375.

В пунктах 3 и 6 консоль выдаёт отдельные степени принадлежности. Команда
`python -I examples/workflows.py` объединяет их и показывает работу
двухступенчатого регулятора с ограничениями. Для запуска нужен файл
[factor_bounds.py](../../research/factor_bounds.py) в исходном каталоге
`research`. Для остальных численных проверок абсолютный допуск равен 1e-12.

## Объединение независимых факторов

[Пример](../../examples/workflows.py) использует [исследование #470](../adr/0035-multifactor-scoring.md).
По четырём нормированным оценкам вычислим `W = 0.4a + 0.25b + 0.2c + 0.15d`,
`T = min(a, b + c − bc)` и `S = max(W,T)`. Отчёт сохраняет слагаемые,
промежуточное значение и выбранную ветвь. К исходному S без округления
применяется историческая универсальная нечёткая шкала. При совпадении
максимумов выбирается последний. Рядом с меткой выведены все пять степеней.

- Для `(0.8, 0.6, 0.5, 0.2)` получаем W = 0,60 и T = S = 0,80 (High). При уменьшении b до 0,5 оценка S снижается до 0,75.
- Для `(0.2, 0.8, 0.6, 0.4)` получаем W = S = 0,46 (Med) и T = 0,20. При равных весах W и S возрастают до 0,50.
- Четыре оценки по 0,5 дают равенство ветвей. Четыре нуля дают допустимую нулевую оценку.
- Без b в первом примере доля наблюдаемых весов равна 0,75. Веса неотрицательны, наклон выражения по b равен `1 − c`, минимум и максимум сохраняют порядок. Подстановка b = 0 и b = 1 даёт достижимые границы W от 0,45 до 0,70, а T и S от 0,50 до 0,80. Степень принадлежности внутри интервала может превысить обе крайние. В режиме отказа от оценки итогового балла нет.

См. [слабое покрытие #404](../site/content/ru/guides/scale-design.md#weak-winner)
и [выбор метода #468](../site/content/ru/guides/which-method.md).

## Ограничение команды вентилятора

В модели `vent` оба входа нормированы. При взаимодополняющих линейных
функциях, конъюнкции произведением и равных весах сумма активаций равна
единице. Следствия (0, 1/4, 3/4, 1) дают долю мощности
`(3 × heat + humidity) / 4`. Для `(0.75, 0.25)` активации равны
(3, 1, 9, 3)/16. Вклады (0, 1, 27, 12)/64 дают 0,625.
При доступной мощности 1 или 0,625 запрос не меняется. При 0,5 получаем
команду 0,5, при нуле — ноль. Сохраняем исходную трассировку и ограничиваем
только итоговую команду независимо заданными минимумом и максимумом.

Если минимум выше доступной мощности, отсутствует измерение или все веса
равны нулю, команда отсутствует. Причины соответственно `infeasible`,
`missing` и `no-activation`. Некорректная доля вызывает ошибку.
Наблюдаемые (0, 0) дают нулевой запрос. Предыдущая команда не используется.

В `stages` первая модель объединяет `(0.9, 0.4, 0.9, 0.25)` с весами
(3, 1, 4, 2). Оценка 0,9 поступает на вход тепловой нагрузки второй
модели. При влажности 0,4 получаем 0,775 в пределах от 0,35 до 0,8.
Здесь есть явная зависимость, в отличие от [независимых выходов](../site/content/ru/api/modern/composition.md).
Тесты проверяют оба направления до ограничений на сетке 9 × 9 и пять уровней
доступной мощности. Насыщение может скрыть нарушение монотонности.
См. [диагностику по выборке #409](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/409).
