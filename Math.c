#include "Physics.h"
#include "Math.h"

/*

    Basic math tools. Triangle functions, integration.

*/
double sine(double angle)
{
    double Cangle = angle;
    while (Cangle >= 180 || Cangle <= -180)
    {
        if (Cangle >= 180)
            Cangle -= 360;
        else if (Cangle <= -180)
            Cangle += 360;
    }
    double Triangle_angle = (Cangle / 180) * PI;

    // Taylor expansion.
    double T3 = Triangle_angle * Triangle_angle * Triangle_angle;
    double T5 = Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle;
    double T7 = Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle;
    double Answer = Triangle_angle - (T3 / 6) + (T5 / 120) - (T7 / 5040);
    return Answer;
}

double cosine(float angle)
{
    double Cangle = angle;
    while (Cangle >= 180 || Cangle <= -180)
    {
        if (Cangle >= 180)
            Cangle -= 360;
        else if (Cangle <= -180)
            Cangle += 360;
    }
    double Triangle_angle = (Cangle / 180) * PI;
    double T2 = Triangle_angle * Triangle_angle;
    double T4 = Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle;
    double T6 = Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle;
    double T8 = Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle * Triangle_angle;
    double Answer = 1 - (T2 / 2) + (T4 / 24) - (T6 / 720) + (T8 / 40320);
    return Answer;
}

double tangent(double angle)
{
    double Answer = sine(angle) / cosine(angle);
    return Answer;
}

double arcsin(double value)
{
    double answer;
    double T3 = value * value * value;
    double T5 = value * value * value * value * value;
    double T7 = value * value * value * value * value * value * value;
    answer = value + (T3 / 6) + (3 * T5 / 40) + (5 * T7 / 112);
    return answer;
}

double arccos(double value)
{
    double answer;
    answer = (PI / 2) - arcsin(value);
    return answer;
}

double arctan(double value)
{
    double answer;
    double T3 = value * value * value;
    double T5 = value * value * value * value * value;
    double T7 = value * value * value * value * value * value * value;
    double T9 = value * value * value * value * value * value * value * value * value;
    double T11 = value * value * value * value * value * value * value * value * value * value * value;
    answer = value - (T3 / 3) + (T5 / 5) - (T7 / 7) + (T9 / 9) - (T11 / 11);
}

float integration(float step,
                  float forhead_value,
                  float after_value)
{
    return ((forhead_value + after_value) * step / 2);
}

double sqrt(float number)
{
    // Newton Iteration.
    // Get the Iteration numbers.
    int Iteration;
    if (number <= 100.0f)
        Iteration = 5;
    else if (number < 1000.0f)
        Iteration = 8;
    else if (number < 10000.f)
        Iteration = 10;
    else
        Iteration = 15;

    float guess = number * 0.5f;

    for (int i = 0; i < Iteration; i++)
    {
        guess = 0.5f * (guess + number / guess);
    }

    return guess;
}

float abs(float number)
{
    if (number <= 0)
        return (0 - number);
    else
        return number;
}

/*

    Geometry.

*/
// Distance
float pp_distance(Vec3 pointer1,
                  Vec3 pointer2)
{
    float distance;
    float dx = pointer1.x - pointer2.x;
    float dy = pointer1.y - pointer2.y;
    float dz = pointer1.z - pointer2.z;
    distance = sqrt(dx * dx + dy * dy + dz * dz);
    return distance;
}

// Vector transformation.
Vec3 Normalize(Vec3 vector)
{
    if (vector.x <= 0.00001 && vector.y <= 0.00001 && vector.z <= 0.00001)
    {
        vector.x = 0;
        vector.y = 0;
        vector.z = 0;
        return vector;
    }
    float bottom = sqrt(vector.x * vector.x + vector.y * vector.y + vector.z * vector.z);
    vector.x = vector.x / bottom;
    vector.y = vector.y / bottom;
    vector.z = vector.z / bottom;
    return vector;
}

Vec3 add_vector(Vec3 vector1,
                Vec3 vector2)
{
    Vec3 SumVector;
    SumVector.x = vector1.x + vector2.x;
    SumVector.y = vector1.y + vector2.y;
    SumVector.z = vector1.z + vector2.z;
    return SumVector;
}

Vec3 Numerical_Vector(Vec3 vector,
                      float num)
{
    Vec3 answer;
    answer.x = vector.x * num;
    answer.y = vector.y * num;
    answer.z = vector.z * num;
    return answer;
}
