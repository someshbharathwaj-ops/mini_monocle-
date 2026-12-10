from monocle.collector import get_collection
from monocle.analyzer  import  analyzer
from monocle.generator import generator
from monocle.prioritizer import prioritize_experiments

def main():
    dependency_graph = get_collection()
    analysis = analyzer(dependency_graph)
    generate = generator(analysis)
    final_list = prioritize_experiments(generate,dependency_graph)
    print("COLLECTOR:", dependency_graph)
    print("ANALYZER:", analysis)
    print("GENERATOR:", generate)
    print("PRIORITIZER:", final_list)
    return final_list


if __name__ == "__main__" :
    print(main())