import os
from glob import glob
from setuptools import find_packages, setup

package_name = "patrol_sim"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (os.path.join("share", package_name, "launch"), glob("launch/*.py")),
        (os.path.join("share", package_name, "urdf"), glob("urdf/*")),
        (os.path.join("share", package_name, "worlds"), glob("worlds/*.sdf")),
        (os.path.join("share", package_name, "config"), glob("config/*.yaml")),
        (os.path.join("share", package_name, "maps"), glob("maps/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="patrol",
    maintainer_email="patrol@example.com",
    description="Smart patrol robot simulation",
    license="MIT",
    entry_points={
        "console_scripts": [
            "mission_node = patrol_sim.mission_node:main",
            "vision_node = patrol_sim.vision_node:main",
            "odom_tf_node = patrol_sim.odom_tf_node:main",
            "sim_lidar_node = patrol_sim.sim_lidar_node:main",
            "mapper_node = patrol_sim.mapper_node:main",
            "virtual_camera_node = patrol_sim.virtual_camera_node:main",
        ],
    },
)
