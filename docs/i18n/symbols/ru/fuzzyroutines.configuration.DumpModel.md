<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Возвращает каноническое представление самостоятельной конфигурации в байтах JSON формата v1.

Args:
    configuration: Неизменяемый снимок, полученный при загрузке или сборке.

Returns:
    Детерминированная последовательность байтов UTF-8 с ключами, отсортированными в порядке ASCII, и завершающим переводом строки LF.

Raises:
    ConfigurationError: Исходное значение или привязку невозможно закодировать.
    ImportError: Недоступно дополнение для проверки конфигурации.
