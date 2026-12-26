<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Воспроизведение исследовательского сравнения Sugeno

[English](sugeno-benchmarks.md)

[ADR-0045](../adr/0045-trainable-sugeno-benchmarks.md) проверяет существующий
прототип CPU float64 на регрессионных выборках Diabetes и Linnerud из
scikit-learn. В сравнении участвуют фиксированные правила, несколько
вариантов обучения параметров Sugeno, вариант с двумя активными правилами,
MLP и среднее обучающей выборки. Зависимости нужны только для исследования.

Из корня репозитория установите дополнительные зависимости для CPU и
загрузчиков выборок, затем запустите сравнение с тремя начальными числами.
В отчёте сохраняются хеши исходников и разбиений, ошибки отдельных прогонов,
сопоставление со скалярным вычислителем и замеры ресурсов. В отчёт входят
только сводные данные.

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu -r examples/neural/requirements.txt
python -m pip install -r research/requirements-sugeno-benchmarks.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m research.run_sugeno_benchmarks > /tmp/sugeno-benchmarks.json
```

Для короткой проверки запуска добавьте `--dataset linnerud --seed 428 --epochs 2`.
Каждый прогон проверяет численные производные перед обучением и сопоставляет
все зафиксированные прогнозы Sugeno на отложенных данных со скалярным
вычислителем. Короткий прогон проверяет исполнение сценария. Решение о
сохранении исследовательского статуса основано на всех шести прогонах.
[Записанные сводные результаты](../../research/results/sugeno-benchmarks.json)
