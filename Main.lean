import AutoPort.Plan

open Lean AutoPort


def hasExactKeys (j : Json) (expected : List String) : Bool :=
  match j.getObj? with
  | .error _ => false
  | .ok obj =>
      let actual := obj.toList.map Prod.fst
      actual.length == expected.length && expected.all (fun key => actual.contains key)

def field? (j : Json) (key : String) : Option Json :=
  match j.getObjVal? key with
  | .ok value => some value
  | .error _ => none

def arrayHasKeys (j : Json) (expected : List String) : Bool :=
  match j.getArr? with
  | .error _ => false
  | .ok values => values.all (fun value => hasExactKeys value expected)

def strictPlanKeys (j : Json) : Bool :=
  hasExactKeys j ["schema_version", "plan_id", "route", "source", "target", "source_tensors", "target_tensors", "mappings", "required_target_names", "resources"] &&
  (match field? j "source" with
   | some v => hasExactKeys v ["format", "revision", "file_sha256", "file_size_bytes"]
   | none => false) &&
  (match field? j "target" with
   | some v => hasExactKeys v ["runtime", "version", "platform"]
   | none => false) &&
  (match field? j "resources" with
   | some v => hasExactKeys v ["input_bytes", "staging_bytes", "output_bytes", "budget_bytes"]
   | none => false) &&
  (match field? j "source_tensors" with
   | some v => arrayHasKeys v ["name", "storage_kind", "shape", "element_bytes", "offset_bytes", "byte_length", "file_size_bytes"]
   | none => false) &&
  (match field? j "target_tensors" with
   | some v => arrayHasKeys v ["name", "storage_kind", "shape", "element_bytes", "offset_bytes", "byte_length", "file_size_bytes"]
   | none => false) &&
  (match field? j "mappings" with
   | some v => arrayHasKeys v ["source_name", "target_name", "disposition", "reason"]
   | none => false)

def runPlan (path : String) : IO UInt32 := do
  let raw ← IO.FS.readFile path
  match Json.parse raw with
  | .error e =>
      IO.eprintln s!"JSON_PARSE_ERROR: {e}"
      return 2
  | .ok json =>
      if !strictPlanKeys json then
        IO.eprintln "PLAN_DECODE_ERROR: unknown or missing object fields"
        return 2
      match fromJson? (normalizeIntegralNumbers json) with
      | .error e =>
          IO.eprintln s!"PLAN_DECODE_ERROR: {e}"
          return 2
      | .ok (plan : Plan) =>
          if checkPlan plan then
            IO.println s!"LEAN_PLAN_WELL_FORMED plan_id={plan.plan_id}"
            return 0
          else
            IO.eprintln s!"LEAN_PLAN_REJECTED plan_id={plan.plan_id}"
            return 1

def main (args : List String) : IO UInt32 := do
  match args with
  | [path] => runPlan path
  | _ =>
      IO.eprintln "usage: lake exe plancheck <plan.json>"
      return 2
