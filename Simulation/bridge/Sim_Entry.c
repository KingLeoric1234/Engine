/*
    Sim_Entry.c -- DLL entry: scene + step loop + instrumentation.

    Only public Math.c / Physics.c functions are called here; those files are
    not touched by a single byte. Scene parameters mirror default_scene() in
    sim_record.py one to one, so the two traces can be compared value by value.
*/

#include "..\..\Headers.h"

#if defined(_WIN32)
#define SIM_EXPORT __declspec(dllexport)
#else
#define SIM_EXPORT
#endif

/* --- Scene parameters (changing these means changing the scene) --------- */
#define BODY1_DIAMETER 1.0f
#define BODY1_SPEED 4.0f
#define BODY1_DIR_X 1.0f
#define BODY1_DIR_Y 1.0f
#define BODY1_DIR_Z 1.0f

#define BODY2_DIAMETER 1.0f
#define BODY2_START_X 1.2f
#define BODY2_START_Y 1.2f
#define BODY2_START_Z 1.2f
#define BODY2_FORCE_X 0.2f
#define BODY2_FORCE_Y 0.2f
#define BODY2_FORCE_Z 0.2f
#define BODY2_MASS 10.0f

/* --- Scene state -------------------------------------------------------- */
static Shape g_body1;
static Shape g_body2;
static Speed g_body1_speed;
static Speed g_body2_speed;
static Force g_body2_force;
static Mass g_body2_mass;
static PhysicsTime g_clock;

static Vec3 vec3(float x, float y, float z)
{
    Vec3 v;
    v.x = x;
    v.y = y;
    v.z = z;
    return v;
}

/*
    A magnitude of the driver's own. The per step displacement lives around 1e-4,
    while the sqrt in Math.h picks its iteration count by magnitude brackets, so
    it never settles at numbers that small. This gives the driver layer an
    unmetered Newton iteration used only to rebuild "speed of this step"; the
    engine arithmetic itself is untouched.
*/
static double magnitude3d(double x, double y, double z)
{
    double s = x * x + y * y + z * z;
    double guess;
    double ax, ay, az;
    int i;

    if (s <= 0.0)
        return 0.0;

    ax = (x < 0.0) ? -x : x;
    ay = (y < 0.0) ? -y : y;
    az = (z < 0.0) ? -z : z;

    guess = (ax > ay) ? ax : ay;
    if (az > guess)
        guess = az;
    if (guess <= 0.0)
        guess = 1e-30;

    for (i = 0; i < 12; i++)
        guess = 0.5 * (guess + s / guess);

    return guess;
}

static void scene_build(void)
{
    g_body1.shape = 0; /* 0: sphere */
    g_body1.Length = BODY1_DIAMETER;
    g_body1.width = BODY1_DIAMETER;
    g_body1.height = BODY1_DIAMETER;
    g_body1.corePos = vec3(0.0f, 0.0f, 0.0f);

    g_body1_speed.speed = BODY1_SPEED;
    g_body1_speed.Direction = vec3(BODY1_DIR_X, BODY1_DIR_Y, BODY1_DIR_Z);

    g_body2.shape = 0;
    g_body2.Length = BODY2_DIAMETER;
    g_body2.width = BODY2_DIAMETER;
    g_body2.height = BODY2_DIAMETER;
    g_body2.corePos = vec3(BODY2_START_X, BODY2_START_Y, BODY2_START_Z);

    g_body2_force = apply_force(vec3(BODY2_FORCE_X, BODY2_FORCE_Y, BODY2_FORCE_Z));
    g_body2_mass.mass = BODY2_MASS;
    g_body2_speed.speed = 0.0f;
    g_body2_speed.Direction = vec3(0.0f, 0.0f, 0.0f);

    g_clock.total_steps = 0;
}

/*
    Run steps steps. Each step opens a frame header, then feeds its metrics to
    the sinks one by one. Returns the number of steps actually executed.
*/
SIM_EXPORT int Sim_Run(int steps)
{
    int i;
    int done = 0;

    if (steps <= 0)
        return 0;

    Trace_Reset();
    scene_build();

    for (i = 0; i < steps; i++)
    {
        Vec3 prev1;
        Vec3 delta1;
        Vec3 prev2;
        Vec3 dir2;
        double dx2, dy2, dz2;
        double mag2;
        unsigned char hit;

        Physics_Tick(&g_clock);
        Trace_BeginStep(&g_clock);

        /* Body 1: Transform_Movement overwrites corePos with the step delta,
           so keep the previous position first and add it back. */
        prev1 = g_body1.corePos;
        delta1 = Transform_Movement(&g_body1, g_body1_speed);
        g_body1.corePos = add_vector(prev1, delta1);

        /* Body 2: Simulate_Movement advances its own position by one step. */
        prev2 = g_body2.corePos;
        Simulate_Movement(&g_body2, g_body2_force, g_body2_mass, g_body2_speed);

        /*
            Subtract in double: both coordinates are above 1, and a float
            subtraction there cancels the high bits and throws away the low
            digits of the displacement. Speed and direction would drift with it.
        */
        dx2 = (double)g_body2.corePos.x - (double)prev2.x;
        dy2 = (double)g_body2.corePos.y - (double)prev2.y;
        dz2 = (double)g_body2.corePos.z - (double)prev2.z;

        /*
            Simulate_Movement returns the position only and never hands back the
            new Speed, so the driver rebuilds that state from this step's
            displacement: displacement = unit direction * speed, hence the
            magnitude is the speed and the direction is the unit vector.
            The direction is obtained by dividing by that magnitude rather than
            through Normalize: the displacement is around 1e-4 and Normalize's
            sqrt brackets its iteration count for ordinary magnitudes, so at
            that size it returns a vector whose length is not 1.
        */
        mag2 = magnitude3d(dx2, dy2, dz2);
        g_body2_speed.speed = (float)mag2;
        if (mag2 > 0.0)
        {
            dir2.x = (float)(dx2 / mag2);
            dir2.y = (float)(dy2 / mag2);
            dir2.z = (float)(dz2 / mag2);
        }
        else
        {
            dir2.x = 0.0f;
            dir2.y = 0.0f;
            dir2.z = 0.0f;
        }
        g_body2_speed.Direction = dir2;

        hit = Sphere_Collider(g_body1, g_body2);

        /* --- Instrumentation: the 16 metrics of this step ----------------- */
        Trace_Record(TR_BODY1_POS_X, g_body1.corePos.x);
        Trace_Record(TR_BODY1_POS_Y, g_body1.corePos.y);
        Trace_Record(TR_BODY1_POS_Z, g_body1.corePos.z);

        Trace_Record(TR_BODY1_DIR_X, g_body1_speed.Direction.x);
        Trace_Record(TR_BODY1_DIR_Y, g_body1_speed.Direction.y);
        Trace_Record(TR_BODY1_DIR_Z, g_body1_speed.Direction.z);
        Trace_Record(TR_BODY1_SPEED, g_body1_speed.speed);

        Trace_Record(TR_BODY1_STEP_DX, delta1.x);
        Trace_Record(TR_BODY1_STEP_DY, delta1.y);
        Trace_Record(TR_BODY1_STEP_DZ, delta1.z);

        Trace_Record(TR_PAIR_DIST, pp_distance(g_body1.corePos, g_body2.corePos));
        Trace_Record(TR_PAIR_HIT, (float)hit);

        Trace_Record(TR_BODY2_POS_X, g_body2.corePos.x);
        Trace_Record(TR_BODY2_POS_Y, g_body2.corePos.y);
        Trace_Record(TR_BODY2_POS_Z, g_body2.corePos.z);
        Trace_Record(TR_BODY2_SPEED, g_body2_speed.speed);

        done++;
    }

    return done;
}
