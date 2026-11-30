from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(
            package="ornith_nav_ros2",
            executable="nav_node",
            name="ornith_nav_node",
            output="screen",
            parameters=[{
                "server_url": "http://127.0.0.1:8080",
                "max_tokens": 48,
                "timeout_s": 120.0,
                "shots": 6,
                "rules_mode": "lite",
                "cache_prompt": True,
            }],
        ),
        Node(
            package="ornith_nav_ros2",
            executable="nav_gui",
            name="ornith_nav_gui",
            output="screen",
        ),
    ])
