"""Make Cycles bake and render on the GPU when Blender can see one.

Every build script that bakes lighting with Cycles calls use_gpu(scene) once before
its first bake. On this project's Mac (Apple M5) that switches Cycles from the CPU to
the 10-core GPU through Metal, which frees the CPU for the other builds and is
usually several times faster. On a machine with no supported GPU it leaves the CPU
in charge and says so, so the same script runs anywhere.

The first GPU bake on a machine compiles Cycles' Metal kernels, which can take a
few minutes; Blender caches them, so later bakes start at once.

Usage, inside a script run by Blender:
    from cycles_gpu import use_gpu
    use_gpu(bpy.context.scene)

Check it on its own:
    Blender --background --factory-startup --python blender/cycles_gpu.py
"""
import bpy

# Backends in order of preference. Blender only offers the ones this machine supports.
BACKENDS = ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI")


def use_gpu(scene: bpy.types.Scene) -> str:
    """Point Cycles at the best GPU backend available. Returns the backend used, or "CPU"."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in BACKENDS:
        try:
            prefs.compute_device_type = backend
        except TypeError:  # this Blender build does not offer the backend
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if not gpus:
            continue
        for device in prefs.devices:
            device.use = device.type == backend  # GPU only: mixing in the CPU slows Metal down
        scene.cycles.device = "GPU"
        print(f"cycles_gpu: baking on {', '.join(d.name for d in gpus)} ({backend})")
        return backend
    scene.cycles.device = "CPU"
    print("cycles_gpu: no supported GPU found, baking on the CPU")
    return "CPU"


if __name__ == "__main__":
    assert use_gpu(bpy.context.scene) in BACKENDS + ("CPU",)
