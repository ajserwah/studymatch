
import json
from sklearn.cluster import KMeans
from sklearn.preprocessing import MultiLabelBinarizer


# STEP 1: Load student information
def load_students():

    with open("data/students.json", "r") as file:
        students = json.load(file)

    return students


# STEP 2: Prepare student features
def prepare_student_data(students):

    student_features = []

    for student in students:

        features = []

        # Add courses
        for course in student["courses"]:
            features.append("course:" + course)

        # Add topics the student needs help with
        for topic in student["needs_help"]:
            features.append("needs_help:" + topic)

        # Add academic strengths
        for strength in student["strengths"]:
            features.append("strength:" + strength)

        # Add availability
        for time in student["availability"]:
            features.append("availability:" + time)

        # Add study preference
        features.append(
            "preference:" + student["study_preference"]
        )

        student_features.append(features)

    # Convert features into numerical values
    encoder = MultiLabelBinarizer()

    student_vectors = encoder.fit_transform(
        student_features
    )

    return student_vectors


# STEP 3: Group students using K-means
def cluster_students():

    students = load_students()

    student_vectors = prepare_student_data(students)

    number_of_clusters = min(2, len(students))

    model = KMeans(
        n_clusters=number_of_clusters,
        random_state=42,
        n_init=10
    )

    clusters = model.fit_predict(student_vectors)

    # STEP 4: Display student groups
    print("\nSTUDYMATCH STUDENT CLUSTERS")
    print("===========================")

    for cluster_number in range(number_of_clusters):

        print(f"\nCLUSTER {cluster_number + 1}")
        print("-------------------------")

        for student, cluster in zip(students, clusters):

            if cluster == cluster_number:

                print(student["name"])


# STEP 5: Run the clustering system
if __name__ == "__main__":

    cluster_students()
