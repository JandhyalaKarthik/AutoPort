import Lean

open Lean

namespace AutoPort

structure Source where
  format : String
  revision : String
  file_sha256 : String
  file_size_bytes : Nat
  deriving Repr, FromJson

structure Target where
  runtime : String
  version : String
  platform : String
  deriving Repr, FromJson

structure Tensor where
  name : String
  storage_kind : String
  shape : List Nat
  element_bytes : Nat
  offset_bytes : Nat
  byte_length : Nat
  file_size_bytes : Nat
  deriving Repr, FromJson

structure Mapping where
  source_name : String
  target_name : String
  disposition : String
  reason : String
  deriving Repr, FromJson

structure Resources where
  input_bytes : Nat
  staging_bytes : Nat
  output_bytes : Nat
  budget_bytes : Nat
  deriving Repr, FromJson

structure Plan where
  schema_version : String
  plan_id : String
  route : String
  source : Source
  target : Target
  source_tensors : List Tensor
  target_tensors : List Tensor
  mappings : List Mapping
  required_target_names : List String
  resources : Resources
  deriving Repr, FromJson

def u64Max : Nat := 18446744073709551615

def asciiWhitespace (c : Char) : Bool :=
  c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == Char.ofNat 12 || c == Char.ofNat 11

def canonicalText (s : String) : Bool :=
  match s.toList with
  | [] => false
  | first :: rest =>
      let last := rest.foldl (fun _ c => c) first
      !(asciiWhitespace first) && !(asciiWhitespace last)

def names (xs : List Tensor) : List String := xs.map Tensor.name

partial def normalizeIntegralNumbers (j : Json) : Json :=
  match j with
  | .num n =>
      if n.exponent == 0 || n.exponent > 20 then
        .num n
      else
        let divisor : Int := Int.ofNat (10 ^ n.exponent)
        if n.mantissa % divisor == 0 then
          .num (JsonNumber.fromInt (n.mantissa / divisor))
        else
          .num n
  | .arr values => .arr (values.map normalizeIntegralNumbers)
  | .obj values => Json.mkObj (values.toList.map (fun (key, value) => (key, normalizeIntegralNumbers value)))
  | other => other

def firstFileSize (xs : List Tensor) : Nat :=
  match xs with
  | [] => 0
  | t :: _ => t.file_size_bytes

def tensorShapeBytes (t : Tensor) : Nat :=
  t.shape.foldl (fun acc dim => acc * dim) t.element_bytes

def uniqueNames (xs : List Tensor) : Prop :=
  (names xs).Nodup

def sourceDispositionCount (p : Plan) (sourceName : String) : Nat :=
  (p.mappings.filter (fun m => m.source_name == sourceName)).length

def targetDispositionCount (p : Plan) (targetName : String) : Nat :=
  (p.mappings.filter (fun m => m.target_name == targetName && m.disposition != "DROP")).length

def mappingExistsSource (p : Plan) (name : String) : Prop :=
  name ∈ names p.source_tensors

def mappingExistsTarget (p : Plan) (name : String) : Prop :=
  name ∈ names p.target_tensors

def tensorWellFormed (t : Tensor) : Prop :=
  canonicalText t.name = true ∧
  t.storage_kind = "dense" ∧
  1 ≤ t.shape.length ∧ t.shape.length ≤ 8 ∧
  (∀ d ∈ t.shape, 0 < d ∧ d ≤ u64Max) ∧
  0 < t.element_bytes ∧ t.element_bytes ≤ u64Max ∧
  t.offset_bytes ≤ u64Max ∧
  t.byte_length ≤ u64Max ∧
  t.file_size_bytes ≤ u64Max ∧
  tensorShapeBytes t = t.byte_length ∧
  t.offset_bytes + t.byte_length ≤ t.file_size_bytes ∧
  t.offset_bytes + t.byte_length ≤ u64Max

def pairwiseNonOverlap (xs : List Tensor) : Prop :=
  ∀ a ∈ xs, ∀ b ∈ xs, a.name ≠ b.name →
    a.offset_bytes + a.byte_length ≤ b.offset_bytes ∨
    b.offset_bytes + b.byte_length ≤ a.offset_bytes

def mappingWellFormed (p : Plan) (m : Mapping) : Prop :=
  canonicalText m.source_name = true ∧
  (m.target_name = "" ∨ canonicalText m.target_name = true) ∧
  (m.reason = "" ∨ canonicalText m.reason = true) ∧
  mappingExistsSource p m.source_name ∧
  (if m.disposition = "DROP" then
    m.target_name = "" ∧ m.reason ≠ ""
   else
    (m.disposition = "COPY" ∨ m.disposition = "TRANSFORM") ∧
    mappingExistsTarget p m.target_name ∧
    targetDispositionCount p m.target_name = 1) ∧
  (if m.disposition = "COPY" then
    ∃ s ∈ p.source_tensors, ∃ t ∈ p.target_tensors,
      s.name = m.source_name ∧ t.name = m.target_name ∧
      s.shape = t.shape ∧ s.element_bytes = t.element_bytes ∧ s.byte_length = t.byte_length
   else True)

def validHexDigit (c : Char) : Bool :=
  (c ≥ '0' && c ≤ '9') || (c ≥ 'a' && c ≤ 'f')

def validHash (s : String) : Prop :=
  s.length = 64 ∧ s.toList.all validHexDigit = true

def PlanWellFormed (p : Plan) : Prop :=
  p.schema_version = "autoport-plan/v1" ∧
  canonicalText p.plan_id = true ∧
  p.route ∈ ["A1", "A2", "B", "C", "BC"] ∧
  canonicalText p.source.format = true ∧ canonicalText p.source.revision = true ∧ validHash p.source.file_sha256 ∧
  p.source.file_size_bytes ≤ u64Max ∧
  canonicalText p.target.runtime = true ∧ canonicalText p.target.version = true ∧ canonicalText p.target.platform = true ∧
  p.source_tensors ≠ [] ∧ p.target_tensors ≠ [] ∧ p.mappings ≠ [] ∧
  uniqueNames p.source_tensors ∧ uniqueNames p.target_tensors ∧
  (∀ t ∈ p.source_tensors, tensorWellFormed t ∧ t.file_size_bytes = p.source.file_size_bytes) ∧
  (∀ t ∈ p.target_tensors, tensorWellFormed t ∧ t.file_size_bytes = firstFileSize p.target_tensors) ∧
  pairwiseNonOverlap p.source_tensors ∧ pairwiseNonOverlap p.target_tensors ∧
  (∀ s ∈ names p.source_tensors, sourceDispositionCount p s = 1) ∧
  (∀ m ∈ p.mappings, mappingWellFormed p m) ∧
  (∀ t ∈ names p.target_tensors, targetDispositionCount p t = 1) ∧
  p.required_target_names.Nodup ∧
  (∀ name ∈ p.required_target_names, canonicalText name = true ∧ mappingExistsTarget p name) ∧
  p.resources.input_bytes ≤ u64Max ∧
  p.resources.staging_bytes ≤ u64Max ∧
  p.resources.output_bytes ≤ u64Max ∧
  p.resources.budget_bytes ≤ u64Max ∧
  p.resources.input_bytes ≥ p.source.file_size_bytes ∧
  p.resources.output_bytes ≥ firstFileSize p.target_tensors ∧
  p.resources.input_bytes + p.resources.staging_bytes + p.resources.output_bytes ≤ p.resources.budget_bytes

def checkPlan (p : Plan) : Bool := decide (PlanWellFormed p)

theorem checkPlan_sound (p : Plan) (h : checkPlan p = true) : PlanWellFormed p := by
  exact of_decide_eq_true h

theorem resourceCheck_sound (p : Plan)
    (h : decide (p.resources.input_bytes + p.resources.staging_bytes + p.resources.output_bytes ≤ p.resources.budget_bytes) = true) :
    p.resources.input_bytes + p.resources.staging_bytes + p.resources.output_bytes ≤ p.resources.budget_bytes := by
  exact of_decide_eq_true h

theorem tensorExtentCheck_sound (t : Tensor)
    (h : decide (t.offset_bytes + t.byte_length ≤ t.file_size_bytes) = true) :
    t.offset_bytes + t.byte_length ≤ t.file_size_bytes := by
  exact of_decide_eq_true h

end AutoPort
