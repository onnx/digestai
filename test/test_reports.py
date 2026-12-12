# Copyright(C) 2024 Advanced Micro Devices, Inc. All rights reserved.
#
# SPDX-License-Identifier: Apache-2.0

import csv
from pathlib import Path

import pytest
import yaml

from digest.model_class.digest_onnx_model import DigestOnnxModel
from digest.model_class.digest_report_model import compare_yaml_files, validate_yaml
from digest.utils import onnx_utils

TEST_DIR = Path(__file__).parent
MODEL_PATH = TEST_DIR / "resnet18.onnx"
EXPECTED_REPORTS = TEST_DIR / "resnet18_reports"


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [("flops", "many"), ("report_schema_version", 999)],
    ids=["wrong-field-type", "unknown-schema-version"],
)
def test_report_schema_rejects_invalid_values(tmp_path, field, invalid_value):
    report = yaml.safe_load((EXPECTED_REPORTS / "resnet18_report.yaml").read_text(encoding="utf-8"))
    report[field] = invalid_value
    invalid_report = tmp_path / "invalid.yaml"
    invalid_report.write_text(yaml.safe_dump(report), encoding="utf-8")

    assert not validate_yaml(str(invalid_report))


@pytest.fixture(scope="module")
def resnet_model():
    model_proto = onnx_utils.load_onnx(str(MODEL_PATH), load_external_data=False)
    optimized_model, _ = onnx_utils.optimize_onnx_model(model_proto)
    return DigestOnnxModel(
        optimized_model,
        onnx_filepath=str(MODEL_PATH),
        model_name=MODEL_PATH.stem,
        save_proto=False,
    )


def test_yaml_report_matches_example(resnet_model, tmp_path):
    output = tmp_path / "resnet18_report.yaml"
    resnet_model.save_yaml_report(str(output))
    # ONNX Runtime versions stamp different opset domains into the optimized model.
    assert compare_yaml_files(
        str(EXPECTED_REPORTS / output.name),
        str(output),
        skip_keys=["report_date", "model_file", "digest_version", "import_list"],
    )


def test_nodes_csv_matches_example(resnet_model, tmp_path):
    output = tmp_path / "resnet18_nodes.csv"
    resnet_model.save_nodes_csv_report(str(output))
    with (EXPECTED_REPORTS / output.name).open(encoding="utf-8", newline="") as expected, output.open(
        encoding="utf-8", newline=""
    ) as actual:
        assert list(csv.reader(actual)) == list(csv.reader(expected))
