

import json
from sklearn.metrics.pairwise import cosine_similarity


# STEP 1: Load student information from JSON
def load_students():

    with open("data/students.json", "r") as file:
        students = json.load(file)

    return students


# STEP 2: Calculate cosine similarity between two sets
def calculate_similarity(set_a, set_b):

    if not set_a or not set_b:
        return 0

    # Get all unique features
    all_items = sorted(set_a.union(set_b))

    # Convert information into numerical vectors
    vector_a = [
        [1 if item in set_a else 0 for item in all_items]
    ]

    vector_b = [
        [1 if item in set_b else 0 for item in all_items]
    ]

    # Calculate cosine similarity
    score = cosine_similarity(vector_a, vector_b)[0][0]

    return float(score)


# STEP 3: Calculate complementary learning compatibility
def calculate_learning_match(student, candidate):

    # Check if the candidate can help the student
    can_help = calculate_similarity(
        set(student["needs_help"]),
        set(candidate["strengths"])
    )

    # Check if the student can help the candidate
    can_exchange = calculate_similarity(
        set(candidate["needs_help"]),
        set(student["strengths"])
    )

    return (can_help + can_exchange) / 2


# STEP 4: Compare student availability
def calculate_availability(student, candidate):

    return calculate_similarity(
        set(student["availability"]),
        set(candidate["availability"])
    )


# STEP 5: Compare study preferences
def calculate_preference(student, candidate):

    if student["study_preference"] == candidate["study_preference"]:
        return 1

    return 0


# STEP 6: Calculate overall compatibility score
def calculate_match(student, candidate):

    # Compare courses
    course_score = calculate_similarity(
        set(student["courses"]),
        set(candidate["courses"])
    )

    # Compare academic strengths and weaknesses
    learning_score = calculate_learning_match(
        student, candidate
    )

    # Compare availability
    availability_score = calculate_availability(
        student, candidate
    )

    # Compare study preferences
    preference_score = calculate_preference(
        student, candidate
    )

    # Apply weighted scoring
    final_score = (
        (0.35 * course_score) +
        (0.40 * learning_score) +
        (0.20 * availability_score) +
        (0.05 * preference_score)
    )

    return round(final_score * 100, 2)


# STEP 7: Recommend suitable study partners
def recommend_students(student_id):

    students = load_students()

    # Find the student requesting recommendations
    current_student = next(
        (s for s in students if s["id"] == student_id),
        None
    )

    if current_student is None:
        print("Student not found.")
        return []

    recommendations = []

    # Compare the student with every other student
    for candidate in students:

        # Do not recommend a student to themselves
        if candidate["id"] == student_id:
            continue

        score = calculate_match(
            current_student, candidate
        )

        recommendations.append({
            "id": candidate["id"],
            "name": candidate["name"],
            "score": score
        })

    # Rank recommendations from highest to lowest
    recommendations.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return recommendations[:5]


# STEP 8: Run the recommendation system
if __name__ == "__main__":

    results = recommend_students(1)

    print("\nSTUDYMATCH RECOMMENDATIONS")
    print("==========================")

    if results:

        for student in results:
            print(
                f'{student["name"]} - '
                f'{student["score"]}% match'
            )

    else:
        print("No recommendations available.")
