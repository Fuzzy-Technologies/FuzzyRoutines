<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Современный публичный API с явными контрактами универсальных множеств и свойств нечётких множеств.

Литерал `__all__` определяет отобранный современный API: неизменяемые фабрики функций принадлежности,
контракты типов, универсальные множества, нечёткие множества и политики. Исторические изменяемые
объекты доступны только через `fuzzyroutines.FuzzyRoutines`; импорт пакета не выполняет
вычислений, ввода-вывода или изменений конфигурации.

В руководстве из установленного пакета показано, как классифицировать числа,
воздерживаться от выбора терма и искать операции в справочнике. Чтобы узнать
версию и прочитать руководство без интернета::

    from importlib.metadata import version
    from importlib.resources import files

    print(version("fuzzyroutines"))
    guide = files("fuzzyroutines").joinpath("offline", "quick-start.en.md")
    print(guide.read_text(encoding="utf-8"))

Руководство на русском языке находится в файле quick-start.ru.md.
