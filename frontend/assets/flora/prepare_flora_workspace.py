"""Prepare a Blender scene and rig scaffold for manual Flora modeling.

This script deliberately creates no character mesh and exports no GLB.
Run it from Blender with:
    blender --python prepare_flora_workspace.py
"""

from pathlib import Path
import math

import bpy
from mathutils import Vector


ASSET_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = ASSET_DIR / "flora-referencia.png"
GLB_PATH = ASSET_DIR / "flora-avatar.glb"

REFERENCE_COLLECTION = "FLORA_REFERENCE"
RIG_COLLECTION = "FLORA_RIG"
MODEL_COLLECTION = "FLORA_MODEL"
STUDIO_COLLECTION = "FLORA_STUDIO"
ARMATURE_OBJECT = "FLORA_AUTO_ARMATURE"
IDENTITY_REVIEW_FLAG = "flora_identity_reviewed"

FACIAL_KEYS = {
    "blink.L": "flora_blink_left",
    "blink.R": "flora_blink_right",
    "jawOpen": "flora_jaw_open",
    "smile": "flora_smile",
    "attention": "flora_attention",
    "surprise": "flora_surprise",
    "concern": "flora_concern",
    "viseme_A": "flora_viseme_a",
    "viseme_E": "flora_viseme_e",
    "viseme_I": "flora_viseme_i",
    "viseme_O": "flora_viseme_o",
    "viseme_U": "flora_viseme_u",
    "viseme_MBP": "flora_viseme_mbp",
    "viseme_FV": "flora_viseme_fv",
}

BONES = (
    ("root", (0, 0, 0), (0, 0, 0.18), None, False),
    ("pelvis", (0, 0, 0.88), (0, 0, 1.12), "root", False),
    ("spine.01", (0, 0, 1.12), (0, 0, 1.38), "pelvis", True),
    ("spine.02", (0, 0, 1.38), (0, 0, 1.62), "spine.01", True),
    ("chest", (0, 0, 1.62), (0, 0, 1.84), "spine.02", True),
    ("neck", (0, 0, 1.84), (0, 0, 2.04), "chest", True),
    ("head", (0, 0, 2.04), (0, 0, 2.48), "neck", True),
    ("jaw", (0, -0.02, 2.30), (0, -0.10, 2.18), "head", False),
    ("eye.L", (-0.08, 0, 2.32), (-0.08, -0.08, 2.32), "head", False),
    ("eye.R", (0.08, 0, 2.32), (0.08, -0.08, 2.32), "head", False),
    ("shoulder.L", (-0.16, 0, 1.78), (-0.37, 0, 1.76), "chest", False),
    ("upper_arm.L", (-0.37, 0, 1.76), (-0.63, 0, 1.67), "shoulder.L", True),
    ("forearm.L", (-0.63, 0, 1.67), (-0.83, 0, 1.52), "upper_arm.L", True),
    ("hand.L", (-0.83, 0, 1.52), (-0.96, -0.02, 1.48), "forearm.L", True),
    ("shoulder.R", (0.16, 0, 1.78), (0.37, 0, 1.76), "chest", False),
    ("upper_arm.R", (0.37, 0, 1.76), (0.63, 0, 1.67), "shoulder.R", True),
    ("forearm.R", (0.63, 0, 1.67), (0.83, 0, 1.52), "upper_arm.R", True),
    ("hand.R", (0.83, 0, 1.52), (0.96, -0.02, 1.48), "forearm.R", True),
    ("thigh.L", (-0.12, 0, 0.92), (-0.14, 0, 0.52), "pelvis", False),
    ("shin.L", (-0.14, 0, 0.52), (-0.14, 0, 0.12), "thigh.L", True),
    ("foot.L", (-0.14, 0, 0.12), (-0.14, -0.22, 0.06), "shin.L", True),
    ("thigh.R", (0.12, 0, 0.92), (0.14, 0, 0.52), "pelvis", False),
    ("shin.R", (0.14, 0, 0.52), (0.14, 0, 0.12), "thigh.R", True),
    ("foot.R", (0.14, 0, 0.12), (0.14, -0.22, 0.06), "shin.R", True),
)


def _get_collection(name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
    if bpy.context.scene.collection.children.get(name) is None:
        bpy.context.scene.collection.children.link(collection)
    return collection


def _remove_generated_objects(collection):
    for obj in tuple(collection.objects):
        if obj.name.startswith("FLORA_AUTO_"):
            bpy.data.objects.remove(obj, do_unlink=True)


def _aim_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _create_reference(collection):
    if not REFERENCE_PATH.is_file():
        raise FileNotFoundError(f"Official Flora reference not found: {REFERENCE_PATH}")

    image = bpy.data.images.load(str(REFERENCE_PATH), check_existing=True)
    reference = bpy.data.objects.new("FLORA_AUTO_OFFICIAL_REFERENCE", image)
    reference.empty_display_type = "IMAGE"
    reference.empty_display_size = 3.2
    reference.location = (0, 0, 1.6)
    reference.rotation_euler = (math.radians(90), 0, 0)
    reference.hide_render = True
    collection.objects.link(reference)


def _create_armature(collection):
    data = bpy.data.armatures.new("FLORA_AUTO_ARMATURE_DATA")
    armature = bpy.data.objects.new(ARMATURE_OBJECT, data)
    collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    edit_bones = {}
    for name, head, tail, parent_name, connected in BONES:
        bone = data.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        edit_bones[name] = bone
        if parent_name:
            bone.parent = edit_bones[parent_name]
            bone.use_connect = connected

    bpy.ops.object.mode_set(mode="OBJECT")
    armature.show_in_front = True
    armature.data.display_type = "STICK"

    head = armature.pose.bones.get("head")
    for property_name in FACIAL_KEYS.values():
        head[property_name] = 0.0
        head.id_properties_ui(property_name).update(
            min=0.0,
            max=1.0,
            soft_min=0.0,
            soft_max=1.0,
            description="Facial control; bake to shape-key animation before GLB export.",
        )
    return armature


def _create_studio(collection):
    camera_data = bpy.data.cameras.new("FLORA_AUTO_CAMERA_DATA")
    camera = bpy.data.objects.new("FLORA_AUTO_CAMERA", camera_data)
    collection.objects.link(camera)
    camera.location = (0, -8, 2.4)
    _aim_at(camera, (0, 0, 1.3))
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 3.4
    bpy.context.scene.camera = camera

    lights = (
        ("FLORA_AUTO_KEY", (2.5, -3.5, 4.0), 700, (1.0, 0.92, 0.78), 3.0),
        ("FLORA_AUTO_FILL", (-3.0, -2.5, 2.8), 400, (0.48, 0.85, 0.65), 3.5),
        ("FLORA_AUTO_RIM", (0.0, 2.0, 3.6), 850, (0.66, 1.0, 0.82), 2.5),
    )
    for name, location, energy, color, size in lights:
        light_data = bpy.data.lights.new(name=f"{name}_DATA", type="AREA")
        light_data.energy = energy
        light_data.color = color
        light_data.shape = "DISK"
        light_data.size = size
        light = bpy.data.objects.new(name, light_data)
        collection.objects.link(light)
        light.location = location
        _aim_at(light, (0, 0, 1.5))


def prepare_facial_shape_keys(mesh_object, armature=None):
    """Create named, unsculpted shape-key slots on a manually modeled face mesh."""
    if mesh_object.type != "MESH":
        raise TypeError("Facial shape keys require a modeled mesh object.")
    if not mesh_object.data.vertices:
        raise ValueError("The facial mesh must contain vertices before adding shape keys.")

    armature = armature or bpy.data.objects.get(ARMATURE_OBJECT)
    if armature is None or armature.type != "ARMATURE":
        raise RuntimeError(f"Required armature not found: {ARMATURE_OBJECT}")

    if mesh_object.data.shape_keys is None:
        mesh_object.shape_key_add(name="Basis", from_mix=False)

    for key_name, property_name in FACIAL_KEYS.items():
        key = mesh_object.data.shape_keys.key_blocks.get(key_name)
        if key is None:
            key = mesh_object.shape_key_add(name=key_name, from_mix=False)
        key.slider_min = 0.0
        key.slider_max = 1.0
        key["flora_sculpt_required"] = True

        if key.driver_find("value") is None:
            curve = key.driver_add("value")
            driver = curve.driver
            driver.type = "SCRIPTED"
            variable = driver.variables.new()
            variable.name = "control"
            variable.type = "SINGLE_PROP"
            variable.targets[0].id = armature
            variable.targets[0].data_path = f'pose.bones["head"]["{property_name}"]'
            driver.expression = "control"

    return tuple(FACIAL_KEYS)


def _shape_key_has_deformation(key, basis, tolerance=1e-5):
    return any(
        sum((a - b) ** 2 for a, b in zip(point.co, base.co)) > tolerance**2
        for point, base in zip(key.data, basis.data)
    )


def validate_flora_for_glb_export():
    """Refuse export until the artist supplies and reviews a real, rigged model."""
    errors = []
    scene = bpy.context.scene
    armature = bpy.data.objects.get(ARMATURE_OBJECT)
    model_collection = bpy.data.collections.get(MODEL_COLLECTION)

    if armature is None or armature.type != "ARMATURE":
        errors.append(f"Missing armature object: {ARMATURE_OBJECT}")
    if model_collection is None:
        errors.append(f"Missing modeled character collection: {MODEL_COLLECTION}")
    if not scene.get(IDENTITY_REVIEW_FLAG, False):
        errors.append(
            f"Review Flora against the official image, then set scene['{IDENTITY_REVIEW_FLAG}'] = True."
        )
    if armature is not None and not {"head", "neck"}.issubset(armature.data.bones.keys()):
        errors.append("The rig must contain head and neck bones.")

    meshes = (
        [obj for obj in model_collection.objects if obj.type == "MESH"]
        if model_collection is not None
        else []
    )
    if not meshes:
        errors.append("No real character meshes found in FLORA_MODEL.")

    found_keys = set()
    deformed_keys = set()
    if armature is not None:
        bone_names = set(armature.data.bones.keys())
        for mesh in meshes:
            has_armature_modifier = any(
                modifier.type == "ARMATURE" and modifier.object == armature
                for modifier in mesh.modifiers
            )
            if not has_armature_modifier:
                errors.append(f"{mesh.name} is not bound to the Flora armature.")
            deform_group_indices = {
                group.index for group in mesh.vertex_groups if group.name in bone_names
            }
            if not deform_group_indices:
                errors.append(f"{mesh.name} has no vertex groups for the Flora bones.")
            elif any(
                not any(
                    assignment.group in deform_group_indices and assignment.weight > 1e-5
                    for assignment in vertex.groups
                )
                for vertex in mesh.data.vertices
            ):
                errors.append(f"{mesh.name} contains vertices without Flora bone weights.")

            shape_keys = mesh.data.shape_keys
            if shape_keys is None:
                continue
            basis = shape_keys.key_blocks.get("Basis")
            for key_name in FACIAL_KEYS:
                key = shape_keys.key_blocks.get(key_name)
                if key is None:
                    continue
                found_keys.add(key_name)
                if basis and _shape_key_has_deformation(key, basis):
                    deformed_keys.add(key_name)

    missing_keys = set(FACIAL_KEYS) - found_keys
    flat_keys = found_keys - deformed_keys
    if missing_keys:
        errors.append(f"Missing facial shape keys: {', '.join(sorted(missing_keys))}")
    if flat_keys:
        errors.append(f"These shape keys have no sculpted deformation: {', '.join(sorted(flat_keys))}")

    if errors:
        raise RuntimeError("Flora GLB export blocked:\n- " + "\n- ".join(errors))
    return [armature, *meshes]


def export_flora_glb():
    """Export only after validation; never overwrites an existing GLB."""
    if GLB_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing model: {GLB_PATH}")
    if not hasattr(bpy.ops.export_scene, "gltf"):
        raise RuntimeError("Blender's glTF 2.0 exporter is unavailable; enable/install it first.")

    export_objects = validate_flora_for_glb_export()
    context = bpy.context
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    old_active = context.view_layer.objects.active
    old_selected = list(context.selected_objects)

    try:
        bpy.ops.object.select_all(action="DESELECT")
        for obj in export_objects:
            obj.select_set(True)
        context.view_layer.objects.active = bpy.data.objects[ARMATURE_OBJECT]
        result = bpy.ops.export_scene.gltf(
            filepath=str(GLB_PATH),
            export_format="GLB",
            use_selection=True,
            export_animations=True,
        )
        if "FINISHED" not in result or not GLB_PATH.is_file() or GLB_PATH.stat().st_size == 0:
            raise RuntimeError(f"GLB exporter did not create a valid file at {GLB_PATH}.")
    finally:
        bpy.ops.object.select_all(action="DESELECT")
        for obj in old_selected:
            current = bpy.data.objects.get(obj.name)
            if current is not None:
                current.select_set(True)
        if old_active is not None:
            context.view_layer.objects.active = bpy.data.objects.get(old_active.name)

    return GLB_PATH


def prepare_workspace():
    """Create non-destructive reference, rig, and studio scaffolding only."""
    if not REFERENCE_PATH.is_file():
        raise FileNotFoundError(f"Official Flora reference not found: {REFERENCE_PATH}")

    reference_collection = _get_collection(REFERENCE_COLLECTION)
    rig_collection = _get_collection(RIG_COLLECTION)
    model_collection = _get_collection(MODEL_COLLECTION)
    studio_collection = _get_collection(STUDIO_COLLECTION)
    for collection in (reference_collection, rig_collection, studio_collection):
        _remove_generated_objects(collection)

    _create_reference(reference_collection)
    armature = _create_armature(rig_collection)
    _create_studio(studio_collection)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene[IDENTITY_REVIEW_FLAG] = False
    scene["flora_model_status"] = "REFERENCE_AND_RIG_SCAFFOLD_ONLY"
    scene.cursor.location = (0, 0, 0)
    armature.select_set(False)
    bpy.context.view_layer.objects.active = None

    print("Flora workspace prepared.")
    print(f"Reference: {REFERENCE_PATH}")
    print(f"Modeling collection: {model_collection.name}")
    print("No character mesh or GLB was created. Model and sculpt manually before export.")


if __name__ == "__main__":
    prepare_workspace()
