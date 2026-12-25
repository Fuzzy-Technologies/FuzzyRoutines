# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Contract checks for the named model composition API."""

from dataclasses import replace
from fractions import Fraction
from math import isclose as IsClose
from unittest import TestCase

from examples.inference import BuildModels
from fuzzyroutines import IntegrationDomain, ScalarFuzzySet, Triangle
from fuzzyroutines import composition as compositionApi
from fuzzyroutines.composition import (
    CompositionEvaluationError,
    ModelComposition,
    OutputBinding,
    OutputFailure,
)
from fuzzyroutines.defuzzification import CentroidConvergenceError, CentroidPolicy, Defuzzify
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
    UndefinedResultError,
)
from fuzzyroutines.inference import MamdaniModel, MamdaniResult, SugenoResult


class ModelCompositionTests(TestCase):
    """Preserve scalar semantics and enforce explicit composition boundaries."""

    def test_PublicModuleExportsCompositionContracts(self):
        """Expose only named composition objects and their failure types."""

        self.assertEqual(compositionApi.__all__, [
            "CompositionEvaluationError",
            "FailureCategory",
            "FailurePolicy",
            "ModelComposition",
            "OutputBinding",
            "OutputFailure",
            "OutputRecord",
        ])

    def test_MixedOutputsRetainScalarResultsAndOrder(self):
        """Compare all ordered numerical and trace evidence to scalar calls."""

        mamdani, sugeno, _ = BuildModels()
        domain = IntegrationDomain(0, 1)
        policy = CentroidPolicy(absoluteTolerance=1e-13)
        composition = ModelComposition((
            OutputBinding("response", mamdani, (("risk", "riskScore"),), domain, policy),
            OutputBinding("score", sugeno, (("risk", "riskScore"),)),
            OutputBinding("aggregate", mamdani, (("risk", "riskScore"),)),
        ), "fail-fast")
        coordinate = Fraction(1, 4)
        outputs = composition.Evaluate({"riskScore": coordinate})

        self.assertEqual(composition.inputIds, ("riskScore",))
        self.assertEqual(tuple(output.outputId for output in outputs), ("response", "score", "aggregate"))
        self.assertEqual(outputs[1].outcome, sugeno.Evaluate({"risk": coordinate}))

        points = (0, 0.25, 0.5, 0.75, 1)

        for record, integrationDomain, centroidPolicy in ((outputs[0], domain, policy), (outputs[2], None, None)):
            direct = mamdani.Evaluate({"risk": coordinate}, integrationDomain, centroidPolicy)
            outcome = record.outcome
            self.assertIsInstance(outcome, MamdaniResult)
            self.assertEqual(outcome.value, direct.value)
            self.assertEqual(outcome.method, direct.method)
            self.assertEqual(outcome.integrationDomain, direct.integrationDomain)
            self.assertEqual(outcome.centroidPolicy, direct.centroidPolicy)
            self.assertEqual(outcome.inputGrades, direct.inputGrades)
            self.assertIs(outcome.inputGrades[0].coordinate, coordinate)
            self.assertEqual(outcome.outputSet.universe, direct.outputSet.universe)
            self.assertEqual(
                tuple(outcome.outputSet.Membership(point) for point in points),
                tuple(direct.outputSet.Membership(point) for point in points),
            )

            for trace, directTrace in zip(outcome.rules, direct.rules, strict=True):
                self.assertEqual(trace, replace(directTrace, activatedSet=trace.activatedSet))
                self.assertEqual(trace.activatedSet.universe, directTrace.activatedSet.universe)
                self.assertEqual(
                    tuple(trace.activatedSet.Membership(point) for point in points),
                    tuple(directTrace.activatedSet.Membership(point) for point in points),
                )

        self.assertTrue(
            IsClose(outputs[0].outcome.value, 37 / 96, rel_tol=0, abs_tol=1e-12),
            "The centroid must match the independent piecewise integral at quadrature precision",
        )
        self.assertTrue(
            IsClose(outputs[1].outcome.value, 7 / 20, rel_tol=0, abs_tol=1e-15),
            "The Sugeno result must match the hand-calculated weighted average within binary64 round-off",
        )
        self.assertIsNone(outputs[2].outcome.value)

    def test_AggregateCanUseExplicitDefuzzification(self):
        """Keep supported alternate output selection available on the scalar set."""

        mamdani, _, _ = BuildModels()
        low, high = mamdani.output.terms
        universe = low.fuzzySet.universe
        terms = (
            replace(low, fuzzySet=ScalarFuzzySet(universe, Triangle(0, 0.25, 0.75))),
            replace(high, fuzzySet=ScalarFuzzySet(universe, Triangle(0.25, 0.75, 1))),
        )
        model = replace(mamdani, output=replace(mamdani.output, terms=terms))
        composition = ModelComposition((OutputBinding("response", model, (("risk", "risk"),)),), "fail-fast")
        (record,) = composition.Evaluate({"risk": 0.25})
        outcome = record.outcome
        self.assertIsInstance(outcome, MamdaniResult)
        self.assertEqual(outcome.method, "fuzzy-set")
        self.assertIsNone(outcome.value)
        self.assertEqual(Defuzzify(outcome.outputSet, "som", IntegrationDomain(0, 1)), Fraction(3, 16))

    def test_ExactAliasesDoNotDependOnInputMapOrder(self):
        """Keep same-named scalar inputs independent unless an alias is shared."""

        _, sugeno, _ = BuildModels()
        composition = ModelComposition((
            OutputBinding("risk", sugeno, (("risk", "risk"),)),
            OutputBinding("Risk", sugeno, (("risk", "Risk"),)),
        ), "fail-fast")
        observations = {"Risk": 0.75, "risk": 0.25}
        outputs = composition.Evaluate(observations)

        self.assertEqual(composition.inputIds, ("risk", "Risk"))
        self.assertEqual(outputs, composition.Evaluate(dict(reversed(tuple(observations.items())))))
        self.assertEqual(outputs[0].outcome, sugeno.Evaluate({"risk": 0.25}))
        self.assertEqual(outputs[1].outcome, sugeno.Evaluate({"risk": 0.75}))

    def test_OneExternalIdCanRouteToMultipleScalarNames(self):
        """Share a coordinate within one binding in scalar input declaration order."""

        _, _, sugeno = BuildModels()
        second = replace(sugeno.inputs[0], name="humidity")
        model = replace(sugeno, inputs=(*sugeno.inputs, second))
        binding = OutputBinding("score", model, (("risk", "sensor"), ("humidity", "sensor")))
        composition = ModelComposition((binding,), "fail-fast")
        coordinate = Fraction(1, 4)
        (record,) = composition.Evaluate({"sensor": coordinate})
        self.assertEqual(composition.inputIds, ("sensor",))
        self.assertIsInstance(record.outcome, SugenoResult)
        self.assertEqual(record.outcome, model.Evaluate({"risk": coordinate, "humidity": coordinate}))
        self.assertTrue(all(grade.coordinate is coordinate for grade in record.outcome.inputGrades))

        with self.assertRaisesRegex(InvalidParameterError, "declared scalar names and order"):
            replace(binding, inputs=tuple(reversed(binding.inputs)))

    def test_InvalidInputsNeverInvokeCallbacks(self):
        """Reject missing, extra, misspelled, and invalid values before any output."""

        calls = []

        def CountLow(coordinate):
            """Record membership calls while evaluating the existing ramp."""

            calls.append(coordinate)

            return 1 - coordinate

        _, sugeno, _ = BuildModels()
        variable = sugeno.inputs[0]
        low, high = variable.terms
        counted = replace(low, fuzzySet=ScalarFuzzySet(low.fuzzySet.universe, CountLow))
        tracked = replace(sugeno, inputs=(replace(variable, terms=(counted, high)),))
        bindings = (
            OutputBinding("left", tracked, (("risk", "leftValue"),)),
            OutputBinding("right", tracked, (("risk", "rightValue"),)),
        )

        for policy in ("fail-fast", "per-output"):
            composition = ModelComposition(bindings, policy)

            for inputs in (
                {"leftValue": 0.25},
                {"leftValue": 0.25, "rightValue": 0.25, "extra": 1},
                {"leftValue": 0.25, "RightValue": 0.25},
                {"leftValue": 0.25, "rightValue": float("nan")},
            ):
                with self.assertRaises(InvalidParameterError):
                    composition.Evaluate(inputs)

            with self.assertRaises(InvalidParameterTypeError):
                composition.Evaluate({"leftValue": 0.25, "rightValue": True})

            with self.assertRaisesRegex(InvalidParameterError, "rightValue exceeds the supported scalar range"):
                composition.Evaluate({"leftValue": 0.25, "rightValue": 10**400})

            self.assertEqual(calls, [])

        composition.Evaluate({"rightValue": 0.75, "leftValue": 0.25})
        self.assertEqual(calls, [0.25, 0.75])

    def test_OutputFailurePoliciesPreserveCausesAndLaterResults(self):
        """Stop or continue in output order without inventing a result."""

        calls = []

        def CountLow(coordinate):
            """Record when the success component is evaluated."""

            calls.append(coordinate)

            return 1 - coordinate

        _, sugeno, _ = BuildModels()
        silent = replace(sugeno, rules=tuple(replace(rule, weight=0) for rule in sugeno.rules))
        variable = sugeno.inputs[0]
        low, high = variable.terms
        counted = replace(low, fuzzySet=ScalarFuzzySet(low.fuzzySet.universe, CountLow))
        tracked = replace(sugeno, inputs=(replace(variable, terms=(counted, high)),))
        bindings = (
            OutputBinding("domain", sugeno, (("risk", "outside"),)),
            OutputBinding("undefined", silent, (("risk", "inside"),)),
            OutputBinding("success", tracked, (("risk", "inside"),)),
        )
        inputs = {"inside": 0.25, "outside": 2}
        outputs = ModelComposition(bindings, "per-output").Evaluate(inputs)

        self.assertEqual(tuple(output.outputId for output in outputs), ("domain", "undefined", "success"))
        self.assertIsInstance(outputs[0].outcome, OutputFailure)
        self.assertEqual(outputs[0].outcome.category, "domain")
        self.assertEqual(outputs[1].outcome.category, "undefined")
        self.assertEqual(outputs[2].outcome, sugeno.Evaluate({"risk": 0.25}))
        self.assertEqual(calls, [0.25])

        for selected, outputId, errorType in (
            (bindings, "domain", InvalidDomainError),
            (bindings[1:], "undefined", UndefinedResultError),
        ):
            with self.assertRaises(CompositionEvaluationError) as error:
                selectedInputs = inputs if outputId == "domain" else {"inside": 0.25}
                ModelComposition(selected, "fail-fast").Evaluate(selectedInputs)

            self.assertEqual(error.exception.outputId, outputId)
            self.assertIsInstance(error.exception.__cause__, errorType)

        self.assertEqual(calls, [0.25])

    def test_OutputFailuresKeepScalarErrorCategories(self):
        """Compare convergence, numerical and parameter failures to scalar errors."""

        def InvalidGrade(_):
            """Provide a finite grade outside the valid membership interval."""

            return 2

        mamdani, sugeno, _ = BuildModels()
        low, high = sugeno.inputs[0].terms
        invalid = replace(low, fuzzySet=ScalarFuzzySet(low.fuzzySet.universe, InvalidGrade))
        malformed = replace(sugeno, inputs=(replace(sugeno.inputs[0], terms=(invalid, high)),))
        underflow = replace(sugeno, rules=(replace(sugeno.rules[1], weight=float.fromhex("0x0.0000000000001p-1022")),))
        bindings = (
            OutputBinding("integral", mamdani, (("risk", "risk"),), IntegrationDomain(0, 1), CentroidPolicy(maximumDepth=0)),
            OutputBinding("underflow", underflow, (("risk", "risk"),)),
            OutputBinding("grade", malformed, (("risk", "risk"),)),
        )
        inputs = {"risk": 0.25}
        records = ModelComposition(bindings, "per-output").Evaluate(inputs)

        for binding, record, (category, errorType) in zip(bindings, records, (
            ("convergence", CentroidConvergenceError),
            ("numerical", NumericalError),
            ("parameter", InvalidParameterError),
        ), strict=True):
            with self.assertRaises(errorType) as error:
                if isinstance(binding.model, MamdaniModel):
                    binding.model.Evaluate(inputs, binding.integrationDomain, binding.centroidPolicy)

                else:
                    binding.model.Evaluate(inputs)

            self.assertEqual(record.outcome, OutputFailure(category, str(error.exception)))

    def test_UnexpectedCallbackFailurePropagates(self):
        """Propagate unexpected user exceptions even in per-output mode."""

        def Broken(_):
            """Raise an application error outside the documented scalar errors."""

            raise RuntimeError("callback failed")

        _, sugeno, _ = BuildModels()
        variable = sugeno.inputs[0]
        low, high = variable.terms
        broken = replace(low, fuzzySet=ScalarFuzzySet(low.fuzzySet.universe, Broken))
        failing = replace(sugeno, inputs=(replace(variable, terms=(broken, high)),))
        bindings = (OutputBinding("score", failing, (("risk", "risk"),)),)

        for policy in ("fail-fast", "per-output"):
            with self.assertRaisesRegex(RuntimeError, "callback failed"):
                ModelComposition(bindings, policy).Evaluate({"risk": 0.25})

    def test_InvalidBindingAndOutputCollisionFailEarly(self):
        """Reject colliding outputs, invalid IDs, routing, and centroid options."""

        mamdani, sugeno, _ = BuildModels()
        binding = OutputBinding("score", sugeno, (("risk", "risk"),))

        with self.assertRaisesRegex(InvalidParameterError, "unique"):
            ModelComposition((binding, binding), "fail-fast")

        with self.assertRaisesRegex(InvalidParameterTypeError, "scalar input names must be strings"):
            OutputBinding("score", sugeno, ((None, "risk"),))

        for routes in ((), (("Risk", "risk"),), (("risk", "risk"), ("risk", "other"))):
            with self.assertRaisesRegex(InvalidParameterError, "declared scalar names"):
                OutputBinding("score", sugeno, routes)

        for outputId in (" score", "é", "a" * 65):
            with self.assertRaisesRegex(InvalidParameterError, "ASCII"):
                OutputBinding(outputId, sugeno, (("risk", "risk"),))

        with self.assertRaisesRegex(InvalidParameterError, "Sugeno"):
            OutputBinding("score", sugeno, (("risk", "risk"),), IntegrationDomain(0, 1))

        with self.assertRaisesRegex(InvalidParameterError, "requires integrationDomain"):
            OutputBinding("response", mamdani, (("risk", "risk"),), centroidPolicy=CentroidPolicy())

    def test_ResourceLimitsAcceptBoundaryAndRejectNextSize(self):
        """Exercise the first excluded output, external input, and binding counts."""

        _, sugeno, _ = BuildModels()
        bindings = tuple(OutputBinding(f"o{index}", sugeno, (("risk", "risk"),)) for index in range(65))
        self.assertEqual(len(ModelComposition(bindings[:64], "fail-fast").outputs), 64)

        with self.assertRaisesRegex(InvalidParameterError, "1–64"):
            ModelComposition(bindings, "fail-fast")

        extraVariables = tuple(replace(sugeno.inputs[0], name=f"x{index}") for index in range(1, 257))
        routes = (("risk", "risk"),) + tuple((variable.name, variable.name) for variable in extraVariables)
        largeModel = replace(sugeno, inputs=sugeno.inputs + extraVariables)
        boundedModel = replace(largeModel, inputs=largeModel.inputs[:-1])
        self.assertEqual(len(ModelComposition((
            OutputBinding("score", boundedModel, routes[:-1]),
        ), "fail-fast").inputIds), 256)

        with self.assertRaisesRegex(InvalidParameterError, "distinct input limit"):
            ModelComposition((OutputBinding("score", largeModel, routes),), "fail-fast")

        wideModel = replace(largeModel, inputs=largeModel.inputs[:65])
        wideRoutes = tuple((variable.name, "risk") for variable in wideModel.inputs)
        prefix = tuple(OutputBinding(f"w{index}", wideModel, wideRoutes) for index in range(63))
        self.assertEqual(len(ModelComposition(prefix + bindings[:1], "fail-fast").outputs), 64)
        twoInputs = replace(largeModel, inputs=largeModel.inputs[:2])
        oneTooMany = OutputBinding("last", twoInputs, (("risk", "risk"), ("x1", "risk")))

        with self.assertRaisesRegex(InvalidParameterError, "binding limit"):
            ModelComposition(prefix + (oneTooMany,), "fail-fast")
