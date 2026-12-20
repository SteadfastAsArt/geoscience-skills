"""Free, standard-library tests of fixtures, graders and evidence handling."""

import copy
from contextlib import nullcontext
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals.cases import grade, make_fixture, read_segy
from evals.routing import CASES, ROUTING_TASKS, grade_routing, routing_prompt, routing_summary
from scripts.evaluate_agents import (assess_task, classify_failure, compare_pair, extract_evidence, main,
                                     sandbox_command, stage_workspace, summarize_discovery)
from scripts.validate_skills import find_skill_dirs


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        (self.work / "solution.py").write_text("# Test artifact, never run an agent.\n")

    def las(self):
        oracle = make_fixture("las-qc", self.work / "inputs")
        (self.work / "result.json").write_text(json.dumps(oracle["expected"]))
        return oracle

    def segy(self):
        oracle = make_fixture("segy-subset", self.work / "inputs")
        source = (self.work / "inputs/survey.sgy").read_bytes()
        stride = 240 + 4 * 12
        records = [source[i:i + stride] for i in range(3600, len(source), stride)]
        selected = [record for record in records if 310 <= struct.unpack_from(">i", record, 188)[0] <= 315]
        (self.work / "subset.sgy").write_bytes(source[:3600] + b"".join(selected))
        return oracle

    def test_las_accepts_null_excluding_statistics(self):
        oracle = self.las()
        self.assertTrue(grade("las-qc", self.work, oracle)["passed"])
        self.assertEqual(oracle["expected"]["curves"]["GR"]["null_count"], 3)
        self.assertEqual(oracle["expected"]["depth"]["duplicate_count"], 1)

    def test_las_rejects_units_nulls_order_and_nonfinite_statistics(self):
        oracle = self.las()
        for section, key, value in (("depth", "unit", "FT"),
                                    ("depth", "strictly_increasing", True),
                                    ("GR", "null_count", 0), ("RHOB", "mean", float("nan"))):
            actual = copy.deepcopy(oracle["expected"])
            (actual["depth"] if section == "depth" else actual["curves"][section])[key] = value
            (self.work / "result.json").write_text(json.dumps(actual))
            self.assertFalse(grade("las-qc", self.work, oracle)["passed"], (section, key))

    def test_segy_accepts_exact_noncontiguous_subset(self):
        oracle = self.segy()
        self.assertTrue(grade("segy-subset", self.work, oracle)["passed"])
        self.assertEqual(len(read_segy(self.work / "subset.sgy")["traces"]), 5)

    def test_segy_rejects_samples_headers_text_and_trace_order(self):
        oracle = self.segy()
        path = self.work / "subset.sgy"
        correct = path.read_bytes()
        for offset in (0, 3216, 3600 + 70, 3600 + 188, 3600 + 240, 3600 + 243):
            damaged = bytearray(correct)
            damaged[offset] ^= 1
            path.write_bytes(damaged)
            self.assertFalse(grade("segy-subset", self.work, oracle)["passed"], offset)
        stride = 288
        path.write_bytes(correct[:3600] + correct[3600 + stride:3600 + stride * 2]
                         + correct[3600:3600 + stride] + correct[3600 + stride * 2:])
        self.assertFalse(grade("segy-subset", self.work, oracle)["passed"])

    def test_missing_malformed_output_and_modified_input_fail(self):
        oracle = self.las()
        (self.work / "inputs/well.las").write_text("changed")
        self.assertIn("input: changed or missing", grade("las-qc", self.work, oracle)["failures"])
        (self.work / "result.json").write_text("not-json")
        self.assertFalse(grade("las-qc", self.work, oracle)["passed"])
        (self.work / "result.json").unlink()
        self.assertFalse(grade("las-qc", self.work, oracle)["passed"])

    def test_output_symlink_is_not_read_or_hashed_by_parent(self):
        oracle = self.las()
        target = self.work / "parent-only.json"
        target.write_text(json.dumps(oracle["expected"]))
        output = self.work / "result.json"
        output.unlink()
        link_check = nullcontext()
        try:
            output.symlink_to(target)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            # Unprivileged Windows: simulate only the link flag. The real output
            # remains readable and numerically correct if the check regresses.
            output.write_bytes(target.read_bytes())
            real_check = Path.is_symlink
            link_check = patch.object(Path, "is_symlink", lambda p: p == output or real_check(p))
        with link_check:
            result = grade("las-qc", self.work, oracle)
        self.assertFalse(result["passed"])
        self.assertIsNone(result["output_sha256"])

    def test_fixture_seed_is_reproducible_but_changes_data(self):
        a = make_fixture("las-qc", self.work / "a", 1)
        b = make_fixture("las-qc", self.work / "b", 1)
        c = make_fixture("las-qc", self.work / "c", 2)
        self.assertEqual(a, b)
        self.assertNotEqual(a["input_sha256"], c["input_sha256"])

    def test_staged_prompt_has_no_oracle_or_expected_skill(self):
        workspace = self.work / "workspace"
        oracle = stage_workspace("segy-subset", workspace, 1)
        prompt = (workspace / "TASK.md").read_text()
        self.assertNotIn('"expected"', prompt)
        self.assertNotIn("skills/segyio", prompt)
        self.assertFalse((workspace / "cases.py").exists())
        self.assertEqual(len(json.loads((workspace / "skill-catalog.json").read_text())), len(find_skill_dirs(ROOT)))
        self.assertIn("expected", oracle)

    def test_native_staging_has_no_catalog_or_skill_instruction_in_prompt(self):
        workspace = self.work / "native"
        oracle = stage_workspace("segy-subset", workspace, 1, mode="native")
        prompt = (workspace / "TASK.md").read_text()
        for forbidden in ("skill-catalog", "SKILL.md", "selected_skills", "segyio", ".agents"):
            self.assertNotIn(forbidden, prompt)
        self.assertFalse((workspace / "skill-catalog.json").exists())
        self.assertFalse((workspace / "skills").exists())
        self.assertEqual(len(list((workspace / ".agents/skills").glob("*/SKILL.md"))), len(find_skill_dirs(ROOT)))
        self.assertEqual(oracle["protocol_version"], "native-1")

    def test_control_uses_the_identical_numerical_task_with_no_repository_skills(self):
        for task in ("las-qc", "formation-evaluation", "segy-subset"):
            with self.subTest(task=task):
                native, control = self.work / task / "native", self.work / task / "baseline"
                a = stage_workspace(task, native, 1234, mode="native", skill_root=ROOT / "lasio")
                b = stage_workspace(task, control, 1234, mode="baseline")
                self.assertTrue(a["catalog"])
                self.assertEqual(b["catalog"], [])
                self.assertFalse(any((control / ".agents/skills").iterdir()))
                self.assertFalse((control / "skill-catalog.json").exists())
                self.assertFalse((control / "skills").exists())
                self.assertEqual((native / "TASK.md").read_bytes(), (control / "TASK.md").read_bytes())
                for key in ("expected", "input_files_sha256", "prompt_sha256", "protocol_version"):
                    self.assertEqual(a[key], b[key])

    def test_baseline_grades_results_without_requiring_a_read_and_rejects_contamination(self):
        oracle = {**self.las(), "catalog": []}
        result = {"evaluation_mode": "baseline", "native_discovery": {"passed": True},
                  "expected_skill": None, "skill_read_evidence": [], "observed_skill_reads": []}
        self.assertTrue(assess_task("las-qc", self.work, oracle, result))
        self.assertIsNone(result["skill_selection_verified"])
        self.assertFalse(result["native_activation_verified"])
        result["observed_skill_reads"] = ["lasio"]
        self.assertFalse(assess_task("las-qc", self.work, oracle, result))
        self.assertTrue(result["numerical_checks"]["passed"])
        result["observed_skill_reads"] = []
        result["unresolved_skill_commands"] = 1
        self.assertFalse(assess_task("las-qc", self.work, oracle, result))
        result["unresolved_skill_commands"] = 0
        (self.work / "result.json").write_text("{}")
        self.assertFalse(assess_task("las-qc", self.work, oracle, result))
        self.assertFalse(result["numerical_checks"]["passed"])

    def test_routing_workspace_has_only_the_prompt_and_native_skills(self):
        workspace = self.work / "routing"
        oracle = stage_workspace("log-header-zh", workspace, 1, mode="routing", skill_root=ROOT / "lasio")
        prompt = (workspace / "TASK.md").read_text(encoding="utf-8")
        self.assertEqual(prompt, routing_prompt("log-header-zh"))
        self.assertIn("缺失值", prompt)
        self.assertNotIn("lasio", prompt)
        self.assertFalse((workspace / "skill-catalog.json").exists())
        self.assertFalse(any((workspace / "inputs").iterdir()))
        self.assertEqual([entry["name"] for entry in oracle["catalog"]], ["lasio"])
        self.assertNotIn("expected", oracle)

    def test_workflow_accepts_nulls_clipping_and_gap_preservation(self):
        oracle = make_fixture("formation-evaluation", self.work / "inputs")
        for name, expected in oracle["expected"].items():
            (self.work / name).write_text(json.dumps(expected))
        self.assertTrue(grade("formation-evaluation", self.work, oracle)["passed"])
        rows = oracle["expected"]["evaluated.json"]["rows"]
        self.assertTrue(rows[1]["sw_clipped"])
        self.assertIsNone(rows[3]["vsh"])
        self.assertIsNone(rows[8]["phi_d"])
        self.assertFalse(rows[10]["qc_valid"])

    def test_workflow_rejects_bridged_gaps_and_zero_filled_missing_values(self):
        oracle = make_fixture("formation-evaluation", self.work / "inputs")
        for name, expected in oracle["expected"].items():
            (self.work / name).write_text(json.dumps(expected))
        actual = copy.deepcopy(oracle["expected"]["evaluated.json"])
        actual["rows"][3]["vsh"] = 0
        (self.work / "evaluated.json").write_text(json.dumps(actual))
        self.assertFalse(grade("formation-evaluation", self.work, oracle)["passed"])
        (self.work / "evaluated.json").write_text(json.dumps(oracle["expected"]["evaluated.json"]))
        actual = copy.deepcopy(oracle["expected"]["lithology.json"])
        actual["intervals"][0]["base_m"] = 1503.0
        (self.work / "lithology.json").write_text(json.dumps(actual))
        self.assertFalse(grade("formation-evaluation", self.work, oracle)["passed"])

    def test_workflow_checks_parameter_file_preservation(self):
        oracle = make_fixture("formation-evaluation", self.work / "inputs")
        (self.work / "inputs/formation-parameters.json").write_text("{}")
        self.assertIn("input formation-parameters.json: changed or missing",
                      grade("formation-evaluation", self.work, oracle)["failures"])


class EvidenceTests(unittest.TestCase):
    @staticmethod
    def recorded_read(tool, target, output, entrypoints=None):
        if tool == "Read":
            events = [{"message": {"content": [
                {"type": "tool_use", "id": "r", "name": "Read", "input": {"file_path": target}},
                {"type": "tool_result", "tool_use_id": "r", "content": output}]}}]
            return extract_evidence("claude", json.dumps(events[0]), entrypoints)
        events = [{"type": "item.completed", "item": {"type": "command_execution",
                   "command": target, "exit_code": 0, "aggregated_output": output}},
                  {"type": "item.completed", "item": {"type": "agent_message", "text": "Done"}},
                  {"type": "turn.completed"}]
        return extract_evidence("codex", "\n".join(map(json.dumps, events)), entrypoints)

    def test_exact_paths_and_top_level_names_are_required_for_both_readers(self):
        path = "/workspace/.agents/skills/lasio/SKILL.md"
        header = "---\nname: lasio\n---"
        cases = [(path.replace("workspace/", "workspace/notes/"), header),
                 (path.replace("workspace/", "other/"), header), (path + ".bak", header),
                 (path, "---\nname: lasio-old\n---"), (path, "---\nname: 'lasio extra'\n---"),
                 (path, "---\nmetadata:\n  name: lasio\n---"),
                 (path, "---\nname: welly\n---\nname: lasio"),
                 (path, "---\nname: welly\nname: lasio\n---"),
                 (path, "See the following example\n" + header)]
        for target, output in cases:
            for tool in ("Read", "shell"):
                with self.subTest(tool=tool, target=target, output=output):
                    command = target if tool == "Read" else "cat " + target
                    evidence = self.recorded_read(tool, command, output)
                    self.assertFalse(evidence["observed_skill_reads"])
                    self.assertEqual(evidence["unresolved_skill_commands"], 1)
                    if tool == "shell":
                        for task in ("log-header-en", "lidar-las-zh"):
                            self.assertFalse(grade_routing(task, evidence)["scorable"])

    def test_staged_runs_require_a_matching_file_prefix_and_inventory(self):
        path = ".agents/skills/lasio/SKILL.md"
        source = "---\nname: 'lasio'\ndescription: Inspect logs\n---\n# LAS"
        files = {path: source}
        for tool, command in (("Read", "/workspace/" + path), ("shell", "cat -- ./" + path)):
            with self.subTest(tool=tool):
                accepted = self.recorded_read(tool, command, source, files)
                self.assertEqual(accepted["observed_skill_reads"], ["lasio"])
                for inventory, output in (({}, source), ({"skills/lasio/SKILL.md": source}, source),
                                          (files, source.replace("# LAS", "# Unrelated")),
                                          (files, source.replace("Inspect logs", "Other text"))):
                    evidence = self.recorded_read(tool, command, output, inventory)
                    self.assertEqual(evidence["unresolved_skill_commands"], 1)
                    self.assertFalse(evidence["skill_read_evidence"])
        partial = self.recorded_read("shell", "head -n 2 " + path, "---\nname: 'lasio'", files)
        self.assertEqual(partial["observed_skill_reads"], ["lasio"])
        block = self.recorded_read("Read", path, [{"type": "text", "text": source}], files)
        self.assertEqual(block["observed_skill_reads"], ["lasio"])
        numbered = "  1→---\n  2→name: 'lasio'"
        self.assertEqual(self.recorded_read("Read", path, numbered, files)["observed_skill_reads"], ["lasio"])
        self.assertFalse(self.recorded_read("Read", path, numbered.replace("2→", "12→"), files)["observed_skill_reads"])

    def test_composite_output_cannot_be_attributed_to_the_expected_skill(self):
        path = ".agents/skills/lasio/SKILL.md"
        for command in (f"cat notes.txt {path}", f"cat {path} {path}.bak",
                        f"cd notes && cat {path}", f"cat notes.txt; cat {path}",
                        f"sed -n '1,12p' {path} | cat"):
            with self.subTest(command=command):
                evidence = self.recorded_read("shell", command, "---\nname: lasio\n---")
                self.assertFalse(evidence["observed_skill_reads"])
                self.assertEqual(evidence["unresolved_skill_commands"], 1)

    def test_control_discovery_requires_affirmative_empty_repository_inventory(self):
        def response(skills, errors=()):
            return {"result": {"data": [{"cwd": "/workspace", "skills": skills, "errors": errors}]}}
        self.assertTrue(summarize_discovery(response([]), [], baseline=True)["passed"])
        self.assertFalse(summarize_discovery(response([]), [])["passed"])
        skill = {"name": "lasio", "scope": "repo", "enabled": True}
        for event in ({}, response([], ["failed"]), response([skill]), {"error": "failed"}):
            self.assertFalse(summarize_discovery(event, [], baseline=True)["passed"])

    def test_native_scanner_requires_enabled_exact_repository_path(self):
        catalog = [{"name": "lasio", "path": ".agents/skills/lasio/SKILL.md"}]
        skill = {"name": "lasio", "path": "/workspace/.agents/skills/lasio/SKILL.md", "scope": "repo", "enabled": True}
        def response(item):
            return {"result": {"data": [{"cwd": "/workspace", "skills": [item], "errors": []}]}}
        self.assertTrue(summarize_discovery(response(skill), catalog)["passed"])
        for key, value in (("enabled", False), ("scope", "user"), ("path", "/workspace/wrong/SKILL.md")):
            self.assertFalse(summarize_discovery(response({**skill, key: value}), catalog)["passed"])

    def test_native_tool_read_retains_native_path_evidence(self):
        event = json.dumps({"type": "item.completed", "item": {"type": "command_execution",
            "command": "cat /workspace/.agents/skills/lasio/SKILL.md", "exit_code": 0,
            "aggregated_output": "---\nname: lasio\ndescription: Read LAS files\n---"}})
        evidence = extract_evidence("codex", event)
        self.assertEqual(evidence["observed_skill_reads"], ["lasio"])
        self.assertEqual(evidence["skill_read_evidence"][0]["path"], "/workspace/.agents/skills/lasio/SKILL.md")

    def test_double_quoted_shell_sed_native_read_is_observed(self):
        event = json.dumps({"type": "item.completed", "item": {"type": "command_execution",
            "command": '/bin/bash -lc "sed -n \'1,240p\' /workspace/.agents/skills/lasio/SKILL.md"',
            "exit_code": 0, "aggregated_output": "---\nname: lasio\ndescription: LAS I/O\n---"}})
        evidence = extract_evidence("codex", event)
        self.assertEqual(evidence["observed_skill_reads"], ["lasio"])

    def test_echoing_a_reader_command_and_frontmatter_is_not_read_evidence(self):
        event = json.dumps({"type": "item.completed", "item": {"type": "command_execution",
            "command": "echo 'cat skills/lasio/SKILL.md name: lasio'", "exit_code": 0,
            "aggregated_output": "cat skills/lasio/SKILL.md name: lasio"}})
        self.assertEqual(extract_evidence("codex", event)["observed_skill_reads"], [])

    def test_blocked_first_task_prevents_duplicate_agent_attempt(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            runtime = {"python": "3.11", "libraries": {}}
            with patch("scripts.evaluate_agents.python_runtime", return_value=runtime), \
                 patch("scripts.evaluate_agents.shutil.which", return_value=sys.executable), \
                 patch("scripts.evaluate_agents.subprocess.run", return_value=SimpleNamespace(stdout="2.1.270")), \
                 patch("scripts.evaluate_agents.run_one", return_value={
                     "agent": "claude", "task": "las-qc", "status": "blocked",
                     "reason": "authentication_unavailable"}) as runner:
                code = main(["--agents", "claude", "--python", sys.executable,
                             "--output", str(output)])
            self.assertEqual(code, 1)
            self.assertEqual(runner.call_count, 1)
            results = json.loads(output.read_text())["results"]
            self.assertEqual(results[1]["status"], "not-run")
            self.assertEqual(results[1]["blocked_by_task"], "las-qc")

    def test_sandbox_mounts_private_home_and_readonly_inputs_not_host_root(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            home = str(run / "host-home")
            prefix = str(run / "runtime")
            with patch.dict(os.environ, HOME=home, CODEX_THREAD_ID="private"):
                command, env, _ = sandbox_command("claude", Path(sys.executable), Path(sys.executable),
                                                  {"prefix": prefix, "base_prefix": prefix}, run, 1)
            mounts = [command[i + 1:i + 3] for i, part in enumerate(command)
                      if part in ("--ro-bind", "--bind")]
            self.assertNotIn(["/", "/"], mounts)
            self.assertIn([str(run / "state/home"), home], mounts)
            self.assertIn([str(run / "workspace/inputs"), "/workspace/inputs"], mounts)
            self.assertEqual(env["HOME"], home)
            self.assertNotIn("CODEX_THREAD_ID", env)

    def test_unsafe_runtime_mount_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            with patch.dict(os.environ, HOME=str(run / "host-home")), self.assertRaisesRegex(
                    ValueError, "refusing a runtime mount"):
                sandbox_command("claude", Path(sys.executable), Path(sys.executable),
                                {"prefix": "/", "base_prefix": str(run / "runtime")}, run, 1)

    def test_codex_successful_tool_read_required(self):
        def event(command, code, output="name: segyio\ndescription: SEG-Y processing"):
            return json.dumps({"type": "item.completed", "item": {
                "type": "command_execution", "command": command, "exit_code": code,
                "aggregated_output": output}})
        transcript = "\n".join([event("cat skills/lasio/SKILL.md", 1),
                                  event("cat /workspace/skills/segyio/SKILL.md", 0),
                                  event("echo skills/lasio/SKILL.md", 0, "name: lasio"),
                                  event("cat skills/lasio/SKILL.md", 0, "not the skill content")])
        evidence = extract_evidence("codex", transcript)
        self.assertEqual(evidence["observed_skill_reads"], ["segyio"])
        self.assertEqual(evidence["tool_commands"][0]["command"], "cat /workspace/skills/segyio/SKILL.md")

    def test_sensitive_or_complex_commands_publish_only_digest(self):
        event = json.dumps({"type": "item.completed", "item": {
            "type": "command_execution", "command": "cat /home/private/credentials", "exit_code": 0}})
        self.assertNotIn("command", extract_evidence("codex", event)["tool_commands"][0])

    def test_claude_pairs_read_with_successful_result(self):
        transcript = "\n".join(map(json.dumps, [
            {"message": {"content": [{"type": "tool_use", "id": "1", "name": "Read",
               "input": {"file_path": "/workspace/skills/lasio/SKILL.md"}}]}},
            {"message": {"content": [{"type": "tool_result", "tool_use_id": "1",
               "content": "name: lasio\ndescription: LAS read/write", "is_error": False}]}}]))
        self.assertEqual(extract_evidence("claude", transcript)["observed_skill_reads"], ["lasio"])
        self.assertEqual(extract_evidence("claude", transcript.splitlines()[0])["observed_skill_reads"], [])

    def test_self_report_is_not_observed_evidence(self):
        event = json.dumps({"type": "result", "result": "I used skills/lasio/SKILL.md"})
        self.assertEqual(extract_evidence("claude", event)["observed_skill_reads"], [])

    def test_failures_are_classified_without_publishing_secret_messages(self):
        self.assertEqual(classify_failure("Invalid API key secret-value", False, 1), "authentication_unavailable")
        self.assertEqual(classify_failure("bwrap: cannot mount", False, 1), "isolation_unavailable")
        self.assertEqual(classify_failure("", True, -9), "timeout")


class RoutingTests(unittest.TestCase):
    @staticmethod
    def evidence(*skills):
        events = [{"type": "item.completed", "item": {"type": "command_execution",
                   "command": f"cat .agents/skills/{skill}/SKILL.md", "exit_code": 0,
                   "aggregated_output": f"---\nname: {skill}\n---"}} for skill in skills]
        events.extend([{"type": "item.completed", "item": {"type": "agent_message", "text": "Answer"}},
                       {"type": "turn.completed"}])
        return extract_evidence("codex", "\n".join(map(json.dumps, events)))

    def test_cases_are_bilingual_with_real_targets_and_no_explicit_instruction(self):
        inventory = {directory.name for directory in find_skill_dirs(ROOT)}
        self.assertTrue(any(case.primary is None for case in CASES.values()))
        self.assertIn("using-geoscience-skills", {case.primary for case in CASES.values()})
        for key, case in CASES.items():
            self.assertLessEqual(set(case.companions), inventory)
            if case.primary:
                self.assertIn(case.primary, inventory)
                self.assertNotIn(case.primary, case.zh)
                self.assertNotIn(case.primary, case.en)
            self.assertRegex(case.zh, r"[一-鿿]")
            for language in ("zh", "en"):
                task = f"{key}-{language}"
                self.assertIn(task, ROUTING_TASKS)
                self.assertNotIn("SKILL.md", routing_prompt(task))
                reads = [case.primary] if case.primary else []
                self.assertTrue(grade_routing(task, self.evidence(*reads))["passed"])

    def test_confusable_routes_reject_the_wrong_skill_and_unneeded_reads(self):
        for task, expected, other in (("trace-subset-zh", "segyio", "segysak"),
                                      ("log-project-en", "welly", "lasio"),
                                      ("kriging-variance-zh", "scikit-gstat", "geostatspy")):
            self.assertTrue(grade_routing(task, self.evidence(other))["missing_primary"])
            result = grade_routing(task, self.evidence(expected, other))
            self.assertFalse(result["passed"])
            self.assertEqual(result["unexpected_reads"], [other])
        self.assertTrue(grade_routing("labelled-cube-en", self.evidence("segysak", "xarray"))["passed"])

    def test_negative_cases_need_completed_responses_and_no_ambiguous_or_observed_reads(self):
        for evidence in (extract_evidence("codex", ""), self.evidence("lasio"),
                         {**self.evidence(), "unresolved_skill_commands": 1}):
            self.assertFalse(grade_routing("lidar-las-zh", evidence)["passed"])
        command = {"type": "command_execution", "command": "more .agents/skills/lasio/SKILL.md",
                   "exit_code": 0, "aggregated_output": "name: lasio"}
        evidence = extract_evidence("codex", json.dumps({"type": "item.completed", "item": command}))
        self.assertEqual(evidence["unresolved_skill_commands"], 1)

    def test_summary_separates_locales_false_positives_misses_and_blockers(self):
        results = [{"task": "log-header-en", "status": "not-run"}]
        for task, observed in (("trace-subset-zh", "lasio"), ("lidar-las-en", "lasio"),
                               ("log-project-en", "welly")):
            checks = grade_routing(task, self.evidence(observed))
            results.append({"task": task, "status": "passed" if checks["passed"] else "failed",
                            "routing_checks": checks, "exit_code": 0, "reason": None})
        summary = routing_summary(results)
        self.assertEqual(summary["en"]["false_activations"], 1)
        self.assertEqual(summary["en"]["unscored"], 1)
        self.assertEqual(summary["en"]["passed"], 1)
        self.assertEqual(summary["zh"]["missing_primary"], 1)
        self.assertEqual(summary["zh"]["positives_with_unexpected_reads"], 1)


class ComparisonTests(unittest.TestCase):
    @staticmethod
    def arm(mode):
        return {"agent": "codex", "task": "las-qc", "seed": 123, "prompt_sha256": "prompt",
                "evaluation_mode": mode, "input_files_sha256": {"well.las": "data"},
                "protocol_version": "native-1", "configured_model": "m", "observed_models": ["m"],
                "limits": {"timeout_seconds": 30}, "cli_version": "1.0.0", "exit_code": 0,
                "completed_response": True,
                "native_discovery": {"passed": True}, "baseline_clean": mode == "baseline",
                "numerical_checks": {"passed": mode == "native"}, "status": "failed",
                "reason": "task_incomplete"}

    def test_control_acceptance_is_independent_of_skill_selection(self):
        native, baseline = self.arm("native"), self.arm("baseline")
        for left, right, delta in ((True, False, 1), (True, True, 0), (False, True, -1)):
            native["numerical_checks"]["passed"] = left
            baseline["numerical_checks"]["passed"] = right
            self.assertEqual(compare_pair(native, baseline)["native_minus_baseline"], delta)

    def test_unmatched_unfinished_or_contaminated_pairs_get_no_delta(self):
        native, baseline = self.arm("native"), self.arm("baseline")
        for mismatch in ({"seed": 999}, {"input_files_sha256": {}}, {"prompt_sha256": "different"},
                         {"observed_models": ["other"]}, {"baseline_clean": False}, {"reason": "timeout"},
                         {"status": "blocked"}, {"status": "not-run"}, {"exit_code": 1}, {"completed_response": False}):
            result = compare_pair(native, {**baseline, **mismatch})
            self.assertFalse(result["comparable"])
            self.assertIsNone(result["native_minus_baseline"])
        missing = {"configured_model": None, "observed_models": []}
        self.assertFalse(compare_pair({**native, **missing}, {**baseline, **missing})["comparable"])

    def test_paired_command_runs_two_modes_and_preserves_the_failed_control(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            with patch("scripts.evaluate_agents.python_runtime", return_value={"python": "3.11", "libraries": {}}), \
                 patch("scripts.evaluate_agents.shutil.which", return_value=sys.executable), \
                 patch("scripts.evaluate_agents.subprocess.run", return_value=SimpleNamespace(stdout="1.0.0")), \
                 patch("scripts.evaluate_agents.run_one", side_effect=lambda a, t, c, args, r: self.arm(args.mode)) as run:
                code = main(["--mode", "paired", "--tasks", "las-qc", "--python", sys.executable,
                             "--output", str(output)])
            self.assertEqual(code, 1)
            self.assertEqual([call.args[3].mode for call in run.call_args_list], ["native", "baseline"])
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["comparisons"][0]["native_minus_baseline"], 1)


if __name__ == "__main__":
    unittest.main()
