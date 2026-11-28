#ifndef PHYSICS_H
#define PHYSICS_H

/*

    Space and Time field.

*/

// Define the unit meter and unit seconds.
#define WORLD_UNIT_METER 1
#define PHYSICS_STEP_SECONDS 0.01
typedef struct
{
    double total_steps;
} PhysicsTime;

void Physics_Tick(PhysicsTime *t);
float PhysicsTime_GetSeconds(PhysicsTime *t);

/*

    Space, Time.

*/
typedef struct
{
    float x, y, z;
} Vec3;

unsigned __stdcall PhysicsThread(void *arg);
float PhysicsTime_GetSeconds(PhysicsTime *t);

/*

    Force.

*/

typedef struct
{
    Vec3 direction_vector;
    float force;
} Force;

Force apply_force(Vec3 Dforce);

/*

    Properties. Object's Size, Volume, Mass.
    But the volume and shape will be abstracted to cube and sphere.

*/

typedef struct
{
    float mass;
} Mass;

typedef struct
{
    int shape; // 0: sphere, 1: cube. Decide the AABB algorithm usage.
    float Length;
    float width;
    float height;
    Vec3 corePos;
    // if Length != Width, Sphere will be ellipsoid. The cube will be cuboid.
} Shape;

/*

    Collider.

*/
unsigned char Sphere_Collider(Shape sphere1,
                              Shape sphere2);

unsigned char Cube_Collider(Shape cube1,
                            Shape cube2);

unsigned char Spe_Cub_Collider(Shape sphere,
                               Shape cube);

/*

    Movement Physics.

*/
typedef struct
{
    float speed;
    Vec3 Direction;
} Speed;

Vec3 Transform_Movement(Shape *object,
                        Speed Nspeed);

Vec3 Simulate_Movement(Shape *object,
                       Force force, Mass Omass, // acceleration.
                       Speed cur_speed);

/*

    Detection.

*/

unsigned char Vector_Null(Force force);
float Work(Force current_force,
           float distance);

#endif // PHYSICS_H