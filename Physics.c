/*

    Space and Time Field.

*/
#include "Physics.h"
#include "Math.h"

// Send a physics time to a function and quantify the time step.
void Physics_Tick(PhysicsTime *t)
{
    t->total_steps++;
}

float PhysicsTime_GetSeconds(PhysicsTime *t)
{
    return t->total_steps * PHYSICS_STEP_SECONDS;
}

unsigned __stdcall PhysicsThread(void *arg)
{
    PhysicsTime running_steps;
    PhysicsTime *r_ptr = &running_steps;
    while (1)
    {
        Physics_Tick(r_ptr);
        Sleep(2);
    }
    return 0;
}

/*

    Force & Apply force.

*/
Force apply_force(Vec3 Dforce)
{
    Force vector;
    Force *ptr = &vector;

    ptr->direction_vector = Normalize(Dforce);
    ptr->force = sqrt(Dforce.x * Dforce.x + Dforce.y * Dforce.y + Dforce.z * Dforce.z);
    return vector;
}

// Check out whether the vector == null.
unsigned char Vector_Null(Force force)
{
    if (force.direction_vector.x == 0.0f, force.direction_vector.y == 0.0f, force.direction_vector.z == 0.0f)
        return 0;
    else
        return 1;
}

float Work(Force current_force,
           float distance)
{
    if (Vector_Null(current_force))
        return distance * current_force.force;
    return 0.0f;
}

/*

    Properties: Object's Size.
    Collider.

*/
unsigned char Sphere_Collider(Shape sphere1,
                              Shape sphere2) // Return 1: hit. Return 0: do not hit. Return 255 (0xFF): error.
{
    if (sphere1.shape != 0 || sphere2.shape != 0)
        return 0xFF;

    float minimal_distance = (sphere1.Length + sphere2.Length) / 2;
    if (abs(pp_distance(sphere1.corePos, sphere2.corePos)) <= minimal_distance)
        return 1;
    else
        return 0;
}

unsigned char Cube_Collider(Shape cube1,
                            Shape cube2)
{
    if (cube1.shape != 1 || cube2.shape != 1)
        return 0xFF;

    float distance_x = abs(cube1.corePos.x - cube2.corePos.x);
    float distance_y = abs(cube1.corePos.y - cube2.corePos.y);
    float distance_z = abs(cube1.corePos.z - cube2.corePos.z);

    if (distance_x > cube1.Length / 2 + cube2.Length / 2)
        return 0;

    if (distance_y > cube1.width / 2 + cube2.width / 2)
        return 0;

    if (distance_z > cube1.height / 2 + cube2.height / 2)
        return 0;

    return 1;
}

unsigned char Spe_Cub_Collider(Shape sphere,
                               Shape cube)
{
    // Find the closest point between cubiod and sphere.
    Vec3 closestPos;
    if (sphere.corePos.x >= (cube.corePos.x + cube.Length / 2))
        closestPos.x = cube.corePos.x + cube.Length / 2;
    else if (sphere.corePos.x <= (cube.corePos.x - cube.Length / 2))
        closestPos.x = cube.corePos.x - cube.Length / 2;
    else
        closestPos.x = sphere.corePos.x;

    if (sphere.corePos.y >= (cube.corePos.y + cube.width / 2))
        closestPos.y = cube.corePos.y + cube.width / 2;
    else if (sphere.corePos.y <= (cube.corePos.y - cube.width / 2))
        closestPos.y = cube.corePos.y - cube.width / 2;
    else
        closestPos.y = sphere.corePos.y;

    if (sphere.corePos.z >= (cube.corePos.z + cube.height / 2))
        closestPos.z = cube.corePos.z + cube.height / 2;
    else if (sphere.corePos.z <= (cube.corePos.z - cube.height / 2))
        closestPos.z = cube.corePos.z - cube.height / 2;
    else
        closestPos.z = sphere.corePos.z;

    float distance = pp_distance(closestPos, sphere.corePos);

    if (distance <= sphere.Length / 2)
        return 1;
    else
        return 0;
}

/*

    Properties: Mass.
    Use mass and force to define the Movement Physics.

*/
// One time-step. Change the coordinate instantly.
Vec3 Transform_Movement(Shape *object,
                        Speed Nspeed)
{
    Vec3 Ndirection = Normalize(Nspeed.Direction);
    object->corePos.x = Nspeed.Direction.x * Nspeed.speed * PHYSICS_STEP_SECONDS;
    object->corePos.y = Nspeed.Direction.y * Nspeed.speed * PHYSICS_STEP_SECONDS;
    object->corePos.z = Nspeed.Direction.z * Nspeed.speed * PHYSICS_STEP_SECONDS;
    return object->corePos;
}

// One time-step. Implicit Euler.
Vec3 Simulate_Movement(Shape *object,
                       Force force, Mass Omass, // acceleration.
                       Speed cur_speed)
{
    if (Omass.mass <= 0.00001)
        return object->corePos;

    Vec3 NextPosition;
    Vec3 Turn = force.direction_vector;
    Vec3 NormNextDir = Normalize(add_vector(Turn, cur_speed.Direction));

    float acceleration = force.force / Omass.mass;
    float next_speed = PHYSICS_STEP_SECONDS * acceleration + cur_speed.speed;

    Vec3 NextDir = Numerical_Vector(NormNextDir, next_speed);
    object->corePos = add_vector(NextDir, object->corePos);

    return object->corePos;
}

/*

    Impulse. Combined with collider3D.
    Using collider to find the normal and apply the collide.

*/

void Impulse(Shape object1, Shape object2,
             Mass mass1, Mass mass2,
             float speed1, float speed2,    // Speed number.
             Vec3 speedDir1, Vec3 speedDir2 // Speed Direction.
)
{
}