import copy
import json
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from model_eval.checker import agent_checker, normal_checker, simple_function_checker
from model_eval.utils import find_description

DATA_ALL = REPO_ROOT / "data_all"


def _make_func_desc(name: str, param_types: dict, required=None) -> dict:
    return {
        "name": name,
        "parameters": {
            "properties": {k: {"type": v} for k, v in param_types.items()},
            "required": list(param_types.keys()) if required is None else required,
        },
    }


def _load_jsonl(path: Path) -> list:
    with path.open("r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


class TestSimpleFunctionCheckerNumericAndBool:
    @pytest.mark.parametrize("schema_type", ["integer", "int"])
    def test_integer_value_checked_and_bool_not_conflated(self, schema_type):
        desc = _make_func_desc("book", {"passengers": schema_type})
        gt = {"book": {"passengers": 1}}

        assert simple_function_checker(desc, {"book": {"passengers": 1}}, gt, "", "normal")["valid"] is True
        assert simple_function_checker(desc, {"book": {"passengers": 1.0}}, gt, "", "normal")["valid"] is True

        wrong = simple_function_checker(desc, {"book": {"passengers": 999999}}, gt, "", "normal")
        assert wrong["valid"] is False

        bool_as_int = simple_function_checker(desc, {"book": {"passengers": True}}, gt, "", "normal")
        assert bool_as_int["valid"] is False

    @pytest.mark.parametrize("schema_type", ["number", "float"])
    def test_float_ground_truth_checked(self, schema_type):
        desc = _make_func_desc("search", {"max_price": schema_type})
        gt = {"search": {"max_price": 10.5}}

        assert simple_function_checker(desc, {"search": {"max_price": 10.5}}, gt, "", "normal")["valid"] is True

        wrong_float = simple_function_checker(desc, {"search": {"max_price": -0.01}}, gt, "", "normal")
        assert wrong_float["valid"] is False

        wrong_int = simple_function_checker(desc, {"search": {"max_price": 10}}, gt, "", "normal")
        assert wrong_int["valid"] is False

    @pytest.mark.parametrize("schema_type", ["number", "float"])
    def test_int_float_numeric_equivalence_and_bool_rejection(self, schema_type):
        desc = _make_func_desc("measure", {"amount": schema_type})
        gt_float = {"measure": {"amount": 10.0}}
        gt_int = {"measure": {"amount": 10}}
        gt_one = {"measure": {"amount": 1.0}}

        assert simple_function_checker(desc, {"measure": {"amount": 10}}, gt_float, "", "normal")["valid"] is True
        assert simple_function_checker(desc, {"measure": {"amount": 10.0}}, gt_int, "", "normal")["valid"] is True
        assert simple_function_checker(desc, {"measure": {"amount": 10}}, gt_int, "", "normal")["valid"] is True

        assert simple_function_checker(desc, {"measure": {"amount": 99}}, gt_int, "", "normal")["valid"] is False
        assert simple_function_checker(desc, {"measure": {"amount": 99.5}}, gt_int, "", "normal")["valid"] is False
        assert simple_function_checker(desc, {"measure": {"amount": True}}, gt_one, "", "normal")["valid"] is False

    def test_boolean_value_checked_and_int_not_conflated(self):
        desc = _make_func_desc("flight", {"nonstop": "boolean"})
        gt_true = {"flight": {"nonstop": True}}
        gt_false = {"flight": {"nonstop": False}}

        assert simple_function_checker(desc, {"flight": {"nonstop": True}}, gt_true, "", "normal")["valid"] is True
        assert simple_function_checker(desc, {"flight": {"nonstop": "true"}}, gt_true, "", "normal")["valid"] is True
        assert simple_function_checker(desc, {"flight": {"nonstop": False}}, gt_false, "", "normal")["valid"] is True
        assert simple_function_checker(desc, {"flight": {"nonstop": "false"}}, gt_false, "", "normal")["valid"] is True

        assert simple_function_checker(desc, {"flight": {"nonstop": False}}, gt_true, "", "normal")["valid"] is False
        assert simple_function_checker(desc, {"flight": {"nonstop": "false"}}, gt_true, "", "normal")["valid"] is False
        assert simple_function_checker(desc, {"flight": {"nonstop": True}}, gt_false, "", "normal")["valid"] is False

        assert simple_function_checker(desc, {"flight": {"nonstop": 1}}, gt_true, "", "normal")["valid"] is False
        assert simple_function_checker(desc, {"flight": {"nonstop": 0}}, gt_false, "", "normal")["valid"] is False

    @pytest.mark.parametrize("lang", ["data_en", "data_zh"])
    def test_shipped_normal_atom_bool_dataset(self, lang):
        prompts = _load_jsonl(DATA_ALL / lang / "data_normal_atom_bool.json")
        answers = _load_jsonl(DATA_ALL / lang / "possible_answer" / "data_normal_atom_bool.json")
        assert len(prompts) == len(answers) > 0

        inverted_checked = 0
        for prompt, answer in zip(prompts, answers):
            gt = answer["ground_truth"]
            gt_list = gt if isinstance(gt, list) else [gt]
            gt0 = gt_list[0]
            model_out = [{re.sub(r"_\d+$", "", k): v} for k, v in gt0.items()]

            res = normal_checker(prompt["function"], model_out, gt0, prompt["question"], "normal_atom_bool")
            assert res["valid"] is True, f"Valid ground truth failed on {lang}/{prompt['id']}: {res}"

            corrupted = copy.deepcopy(model_out)
            changed = False
            for call in corrupted:
                for params in call.values():
                    for pk, pv in list(params.items()):
                        if type(pv) is bool:
                            params[pk] = not pv
                            changed = True
            if changed:
                inverted_checked += 1
                assert not any(
                    normal_checker(prompt["function"], corrupted, cand, prompt["question"], "normal_atom_bool")["valid"]
                    for cand in gt_list
                ), f"Inverted boolean wrongly passed on {lang}/{prompt['id']}"

        assert inverted_checked > 0

    @pytest.mark.parametrize("lang", ["data_en", "data_zh"])
    def test_shipped_normal_atom_number_dataset(self, lang):
        prompts = _load_jsonl(DATA_ALL / lang / "data_normal_atom_number.json")
        answers = _load_jsonl(DATA_ALL / lang / "possible_answer" / "data_normal_atom_number.json")
        assert len(prompts) == len(answers) > 0

        corrupted_checked = 0
        for prompt, answer in zip(prompts, answers):
            gt = answer["ground_truth"]
            gt_list = gt if isinstance(gt, list) else [gt]
            gt0 = gt_list[0]
            model_out = [{re.sub(r"_\d+$", "", k): v} for k, v in gt0.items()]

            res = normal_checker(prompt["function"], model_out, gt0, prompt["question"], "normal_atom_number")
            assert res["valid"] is True, f"Valid ground truth failed on {lang}/{prompt['id']}: {res}"

            corrupted = copy.deepcopy(model_out)
            changed = False
            for call in corrupted:
                for fn_name, params in call.items():
                    desc = find_description(prompt["function"], fn_name)
                    props = desc.get("parameters", {}).get("properties", {}) if desc else {}
                    for pk, pv in list(params.items()):
                        if (
                            pk in props
                            and props[pk]["type"] in ("integer", "int", "number", "float")
                            and isinstance(pv, (int, float))
                            and type(pv) is not bool
                        ):
                            params[pk] = pv + 1
                            changed = True
            if changed:
                corrupted_checked += 1
                assert not any(
                    normal_checker(prompt["function"], corrupted, cand, prompt["question"], "normal_atom_number")[
                        "valid"
                    ]
                    for cand in gt_list
                ), f"Corrupted numeric value wrongly passed on {lang}/{prompt['id']}"

        assert corrupted_checked > 0


class TestAgentChecker:
    def test_empty_model_params_fails(self):
        gt = {"Account": {"balance": 100, "status": "completed"}}
        res = agent_checker({"Account": {}}, gt)
        assert res["valid"] is False
        assert res["error"]

    def test_empty_outer_model_output_fails(self):
        gt = {"Account": {"balance": 100, "status": "completed"}}
        res = agent_checker({}, gt)
        assert res["valid"] is False
        assert res["error"]

    def test_missing_top_level_attribute_fails(self):
        gt = {"Account": {"balance": 100, "status": "completed"}}
        res = agent_checker({"Account": {"balance": 100}}, gt)
        assert res["valid"] is False
        assert any("status" in err for err in res["error"])

    def test_extra_top_level_attribute_fails(self):
        gt = {"Account": {"balance": 100}}
        res = agent_checker({"Account": {"balance": 100, "extra": 1}}, gt)
        assert res["valid"] is False

    def test_non_dict_nested_value_fails_cleanly(self):
        gt = {"MessageApi": {"inbox": {"1": {"message": "hi"}}}}
        res = agent_checker({"MessageApi": {"inbox": None}}, gt)
        assert res["valid"] is False

    def test_bool_int_mismatch_in_agent_state_fails(self):
        gt = {"BaseApi": {"wifi": True, "logged_in": False}}
        res = agent_checker({"BaseApi": {"wifi": 1, "logged_in": 0}}, gt)
        assert res["valid"] is False

    @pytest.mark.parametrize("lang", ["data_en", "data_zh"])
    @pytest.mark.parametrize("fname", ["data_agent_multi_step.json", "data_agent_multi_turn.json"])
    def test_shipped_agent_datasets(self, lang, fname):
        answers = _load_jsonl(DATA_ALL / lang / "possible_answer" / fname)
        assert len(answers) > 0

        for item in answers:
            gt_list = item["ground_truth"]
            if not isinstance(gt_list, list):
                gt_list = [gt_list]
            for gt_cls in gt_list:
                # Exact match must pass
                ok = agent_checker(copy.deepcopy(gt_cls), gt_cls)
                assert ok["valid"] is True, f"Valid agent state failed on {lang}/{fname}/{item['id']}: {ok}"

                # Empty class attributes must fail
                cls_name, attrs = next(iter(gt_cls.items()))
                empty_res = agent_checker({cls_name: {}}, gt_cls)
                assert empty_res["valid"] is False, f"Empty state passed on {lang}/{fname}/{item['id']}"

                # Dropping one expected attribute must fail
                first_attr = next(iter(attrs.keys()))
                partial_attrs = {k: v for k, v in attrs.items() if k != first_attr}
                partial_res = agent_checker({cls_name: partial_attrs}, gt_cls)
                assert partial_res["valid"] is False, (
                    f"Partial state missing {first_attr} passed on {lang}/{fname}/{item['id']}"
                )
