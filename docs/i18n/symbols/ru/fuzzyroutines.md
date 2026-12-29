<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Современный публичный API для описания областей определения и свойств нечётких множеств.

Список `__all__` задаёт состав публичного API. В него входят фабрики неизменяемых функций
принадлежности, контракты типов, универсальные и нечёткие множества, а также политики
вычислений. Изменяемые объекты прежнего API доступны только через `fuzzyroutines.FuzzyRoutines`.
При импорте пакет не выполняет вычислений и операций ввода-вывода и не меняет конфигурацию.

В руководстве из установленного пакета показано, как классифицировать числа,
воздерживаться от выбора терма и искать операции в справочнике. Чтобы узнать
версию и прочитать руководство без интернета::

    from importlib.metadata import version
    from importlib.resources import files

    print(version("fuzzyroutines"))
    guide = files("fuzzyroutines").joinpath("offline", "quick-start.en.md")
    print(guide.read_text(encoding="utf-8"))

Руководство на русском языке находится в файле `quick-start.ru.md`.
